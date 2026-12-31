"""Design preview made by the real export code (so it matches the PDF exactly).

A temporary copy of the journal and issue settings is laid out with up to two
of the issue's own articles, or with invented sample articles when the issue
has none yet. The covers, title page, contents and an article's first two
pages are returned as pictures.
"""

from __future__ import annotations

import hashlib
import io
import shutil
import threading
from pathlib import Path
from typing import Callable

from .assembler.issue import make_plan
from .cover.wrap import cover_pages
from .importers.convert import import_files
from .outputs.interior import build_interior
from .sample_articles import write_samples
from .settings.load_save import IssueFolder, JournalFolder, read_json, write_json

PAGES = [("look", "Complete look"), ("front_cover", "Front cover"), ("spread", "Whole cover with spine"), ("title_page", "Title page"),
         ("contents", "Contents"), ("article_first", "Article: first page"), ("article_next", "Article: next page"),
         ("back_cover", "Back cover")]
# The other parts of an issue, for the Layout screen (made when all_parts is asked).
PART_PAGES = [("inside_front_cover", "Inside front cover"), ("imprint", "Copyright and imprint"),
              ("masthead", "Editorial board"), ("author_index", "Author index"),
              ("aims_scope", "Aims and scope"), ("notes_for_authors", "Notes for authors"),
              ("inside_back_cover", "Inside back cover")]


def _fingerprint(journal_folder: JournalFolder, issue_folder: IssueFolder, ids: list[str], extra: str = "") -> str:
    digest = hashlib.sha256()
    digest.update(extra.encode())
    for path in (journal_folder.journal_file, issue_folder.issue_file):
        digest.update(path.read_bytes())
    for folder in (journal_folder.assets, issue_folder.assets):
        if folder.is_dir():
            for item in sorted(folder.iterdir()):
                digest.update(f"{item.name}:{item.stat().st_size}:{item.stat().st_mtime_ns}".encode())
    for article_id in ids:
        f = issue_folder.article_file(article_id)
        if f.is_file():
            digest.update(f.read_bytes())
    digest.update(b"preview-3")
    return digest.hexdigest()


COVER_ONLY_JOURNAL_PREFIXES = ("cover_", "spine_", "back_")


def _interior_fingerprint(journal_folder: JournalFolder, issue_folder: IssueFolder, ids: list[str],
                          extra: str = "") -> str:
    """Like _fingerprint, but blind to settings that change only the covers and spine, so a cover
    change can reuse the laid-out inside pages."""
    import json

    digest = hashlib.sha256()
    digest.update(extra.encode())
    journal = read_json(journal_folder.journal_file)
    journal = {k: v for k, v in journal.items() if not k.startswith(COVER_ONLY_JOURNAL_PREFIXES)}
    issue = read_json(issue_folder.issue_file)
    issue.pop("cover", None)
    issue.pop("printing", None)
    digest.update(json.dumps(journal, sort_keys=True, default=str).encode())
    digest.update(json.dumps(issue, sort_keys=True, default=str).encode())
    if journal_folder.assets.is_dir():                 # the logo is printed inside too
        for item in sorted(journal_folder.assets.iterdir()):
            digest.update(f"{item.name}:{item.stat().st_size}:{item.stat().st_mtime_ns}".encode())
    for article_id in ids:
        f = issue_folder.article_file(article_id)
        if f.is_file():
            digest.update(f.read_bytes())
    digest.update(b"interior-1")
    return digest.hexdigest()


def _apply_overrides(issue: IssueFolder, layout, all_parts: bool) -> None:
    if layout is None and not all_parts:
        return
    import copy

    changed = issue.load()
    if layout is not None:
        changed.layout = copy.deepcopy(layout)
    if all_parts:
        changed.layout.parts_on = {name: True for name in changed.layout.parts_on}
        for name in ("inside_front_cover", "inside_back_cover", "aims_scope", "notes_for_authors"):
            changed.layout.parts_on[name] = True
        changed.layout.parts_on["author_index"] = True
        if not changed.inside_front_cover.strip():
            changed.inside_front_cover = "Inside front cover: notes or advertising appear here."
        if not changed.inside_back_cover.strip():
            changed.inside_back_cover = "Inside back cover: notes or advertising appear here."
    issue.save(changed)


def _covers_only(journal_folder: JournalFolder, issue_folder: IssueFolder, work: Path, width_px: int,
                 layout, all_parts: bool, say) -> dict[str, bytes] | None:
    """Remake only the covers in the kept preview copy; None when that is not possible."""
    cache, root = work / "cache", work / "copy"
    journal = JournalFolder(root / "journal") if (root / "journal").is_dir() else None
    if journal is None or not (cache / "pages").is_file():
        return None
    issue = IssueFolder(journal, journal.issues_dir / issue_folder.path.name)
    if not issue.issue_file.is_file():
        return None
    say("Making the covers")
    order = read_json(issue.issue_file).get("article_order", [])
    shutil.copyfile(journal_folder.journal_file, journal.journal_file)
    if journal_folder.assets.is_dir():
        shutil.rmtree(journal.assets, ignore_errors=True)
        shutil.copytree(journal_folder.assets, journal.assets)
    data = read_json(issue_folder.issue_file)
    data["article_order"] = order
    write_json(issue.issue_file, data)
    shutil.rmtree(issue.assets, ignore_errors=True)
    if issue_folder.assets.is_dir():
        shutil.copytree(issue_folder.assets, issue.assets)
    else:
        issue.assets.mkdir(parents=True, exist_ok=True)
    _apply_overrides(issue, layout, all_parts)
    issue_settings = issue.load()
    covers = cover_pages(journal, issue, journal.load_journal(), issue_settings)
    names = [name for name, _ in PAGES + PART_PAGES]
    images = {name: (cache / f"{name}.png").read_bytes() for name in names
              if name not in ("front_cover", "back_cover", "spread", "look") and (cache / f"{name}.png").is_file()}
    images["front_cover"] = _render(covers.front, 0, width_px)
    images["back_cover"] = _render(covers.back, 0, width_px)
    try:
        images["spread"] = _spread(journal, issue_settings, covers, int((cache / "pages").read_text()), work,
                                   width_px)
    except Exception:
        pass
    try:
        images["look"] = _look(images)
    except Exception:
        pass
    return images


def _render(pdf_path: Path, index: int, width_px: int) -> bytes:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    try:
        page = pdf[index]
        image = page.render(scale=width_px / page.get_width()).to_pil()
        buffer = io.BytesIO()
        image.save(buffer, "PNG")
        return buffer.getvalue()
    finally:
        pdf.close()


def _spread(journal: JournalFolder, settings, covers, interior_pages: int, work: Path, width_px: int) -> bytes:
    """Back cover | spine | front cover, side by side, as on the printed wrap."""
    from PIL import Image

    from .cover.spine import wrap_size
    from .cover.wrap import physical, spine_pdf
    from .settings.defaults import PAPER_SIZES_MM

    w_mm, h_mm = PAPER_SIZES_MM[settings.layout.page_size]
    size = wrap_size(settings.layout.page_size, max(4, interior_pages), physical(settings), trimmed=True)
    spine_mm = max(size.spine_mm, 3.0)
    spine, _notes = spine_pdf(journal.load_journal(), settings, h_mm, spine_mm, work / "_spine", covers.logo,
                              size.spine_text_allowed)
    half = max(200, width_px // 2)
    pictures = []
    for path, px in ((covers.back, half), (spine, max(6, int(half * spine_mm / w_mm))), (covers.front, half)):
        pictures.append(Image.open(io.BytesIO(_render(path, 0, px))).convert("RGB"))
    # The covers give the height: a very thin spine is drawn a little wider so it can be seen, and
    # must not make the whole picture taller.
    height = max(pictures[0].height, pictures[2].height)
    sheet = Image.new("RGB", (sum(p.width for p in pictures), height), "white")
    x = 0
    for picture in pictures:
        sheet.paste(picture.resize((picture.width, height)), (x, 0))
        x += picture.width
    buffer = io.BytesIO()
    sheet.save(buffer, "PNG")
    return buffer.getvalue()


def _look(images: dict[str, bytes]) -> bytes:
    """The whole style at a glance: back, spine and front on top; article and contents pages below."""
    from PIL import Image

    def load(name):
        return Image.open(io.BytesIO(images[name])).convert("RGB") if name in images else None

    top = load("spread")
    if top is None:
        raise KeyError("spread")
    pages = [p for p in (load("article_first"), load("contents"), load("title_page")) if p is not None][:2]
    gap = 16
    width = top.width
    rows = [top]
    if pages:
        h = int(top.height * 0.92)
        scaled = [p.resize((max(1, int(p.width * h / p.height)), h)) for p in pages]
        row = Image.new("RGB", (sum(p.width for p in scaled) + gap * (len(scaled) - 1), h), "#E7EDF4")
        x = 0
        for p in scaled:
            row.paste(p, (x, 0))
            x += p.width + gap
        if row.width > width:
            row = row.resize((width, int(row.height * width / row.width)))
        rows.append(row)
    sheet = Image.new("RGB", (width, sum(r.height for r in rows) + gap * (len(rows) - 1)), "#E7EDF4")
    y = 0
    for r in rows:
        sheet.paste(r, ((width - r.width) // 2, y))
        y += r.height + gap
    buffer = io.BytesIO()
    sheet.save(buffer, "PNG")
    return buffer.getvalue()


_BUSY = threading.Lock()   # the Design and Cover screens share one preview folder


def build_preview(journal_folder: JournalFolder, issue_folder: IssueFolder, work: Path,
                  progress: Callable[[str], None] | None = None, width_px: int = 560,
                  layout=None, all_parts: bool = False) -> dict[str, bytes]:
    with _BUSY:
        return _build_preview(journal_folder, issue_folder, work, progress, width_px, layout, all_parts)


def _build_preview(journal_folder: JournalFolder, issue_folder: IssueFolder, work: Path,
                   progress: Callable[[str], None] | None = None, width_px: int = 560,
                   layout=None, all_parts: bool = False) -> dict[str, bytes]:
    """Return {page key: PNG} for the pages in PAGES (and PART_PAGES when all_parts) that exist.

    layout: unsaved layout settings to show instead of the issue's saved ones.
    all_parts: switch every page part on for the preview, so each can be seen.
    """
    import json

    say = progress or (lambda message: None)
    settings = issue_folder.load()
    real = [a for a in issue_folder.load_articles(settings) if a.import_status == "ok"][:2]
    ids = [a.id for a in real]
    extra = (json.dumps(layout.to_dict(), sort_keys=True, default=str) if layout is not None else "") + \
        ("all" if all_parts else "")
    key = _fingerprint(journal_folder, issue_folder, ids, extra)
    names = [name for name, _ in PAGES + PART_PAGES]
    cache = work / "cache"
    if (cache / "key").is_file() and (cache / "key").read_text() == key:
        return {name: (cache / f"{name}.png").read_bytes() for name in names if (cache / f"{name}.png").is_file()}
    interior_key = _interior_fingerprint(journal_folder, issue_folder, ids, extra)
    if (cache / "interior_key").is_file() and (cache / "interior_key").read_text() == interior_key:
        # Only the covers or spine changed: the inside pages are already made.
        try:
            images = _covers_only(journal_folder, issue_folder, work, width_px, layout, all_parts, say)
        except Exception:
            images = None
        if images is not None:
            for name, data_png in images.items():
                (cache / f"{name}.png").write_bytes(data_png)
            (cache / "key").write_text(key)
            return images

    root = work / "copy"
    shutil.rmtree(root, ignore_errors=True)
    journal = JournalFolder.create(root / "journal")
    shutil.copyfile(journal_folder.journal_file, journal.journal_file)
    if journal_folder.assets.is_dir():
        shutil.copytree(journal_folder.assets, journal.assets, dirs_exist_ok=True)
    issue = IssueFolder(journal, journal.issues_dir / issue_folder.path.name)
    for sub in ("originals", "work", "articles", "output", "assets"):
        (issue.path / sub).mkdir(parents=True, exist_ok=True)
    data = read_json(issue_folder.issue_file)
    data["article_order"] = []
    write_json(issue.issue_file, data)
    if issue_folder.assets.is_dir():
        shutil.copytree(issue_folder.assets, issue.assets, dirs_exist_ok=True)

    if real:
        say("Preparing the issue's own articles")
        for article in real:
            shutil.copytree(issue_folder.articles_dir / article.id, issue.articles_dir / article.id)
            if (issue_folder.work / article.id).is_dir():
                shutil.copytree(issue_folder.work / article.id, issue.work / article.id,
                                ignore=shutil.ignore_patterns("article.pdf", "article.key"))
            if article.source_file and (issue_folder.path / article.source_file).is_file():
                target = issue.path / article.source_file
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(issue_folder.path / article.source_file, target)
        data["article_order"] = ids
        write_json(issue.issue_file, data)
    else:
        say("Preparing sample articles")
        import_files(issue, issue.load(), write_samples(work / "samples"))

    _apply_overrides(issue, layout, all_parts)

    say("Laying out the pages")
    plan = make_plan(journal, issue, say)
    say("Making the covers")
    issue_settings = issue.load()
    covers = cover_pages(journal, issue, journal.load_journal(), issue_settings)

    wanted = {}
    for spec in plan.pages:
        if spec.kind != "content":
            continue
        if spec.element == "title_page" and "title_page" not in wanted:
            wanted["title_page"] = spec
        elif spec.element == "contents" and "contents" not in wanted:
            wanted["contents"] = spec
        elif all_parts and spec.element in dict(PART_PAGES) and spec.element not in wanted:
            wanted[spec.element] = spec
        elif spec.role == "article" and spec.first_of_article and "article_first" not in wanted:
            wanted["article_first"] = spec
        elif spec.role == "article" and "article_first" in wanted and "article_next" not in wanted \
                and spec.element == wanted["article_first"].element:
            wanted["article_next"] = spec
    images: dict[str, bytes] = {"front_cover": _render(covers.front, 0, width_px)}
    if wanted:
        specs = list(wanted.values())
        # Stamp numbers and headers exactly as the export does, keeping each page's side.
        for name, spec in wanted.items():
            physical = plan.pages.index(spec) + 1
            interior = build_interior(plan, journal.load_journal(), issue_settings, [spec],
                                      physical_start=physical)
            target = work / f"{name}.pdf"
            interior.pdf.save(target)
            interior.close()
            images[name] = _render(target, 0, width_px)
        del specs
    images["back_cover"] = _render(covers.back, 0, width_px)
    try:
        images["spread"] = _spread(journal, issue_settings, covers, len(plan.pages), work, width_px)
    except Exception:
        pass

    try:
        images["look"] = _look(images)
    except Exception:
        pass

    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir(parents=True)
    for name, data_png in images.items():
        (cache / f"{name}.png").write_bytes(data_png)
    (cache / "key").write_text(key)
    (cache / "interior_key").write_text(interior_key)
    (cache / "pages").write_text(str(len(plan.pages)))
    # The laid-out copy is kept, so a later cover-only change can reuse it.
    return images
