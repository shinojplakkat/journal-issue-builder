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
from pathlib import Path
from typing import Callable

from .assembler.issue import make_plan
from .cover.wrap import cover_pages
from .importers.convert import import_files
from .outputs.interior import build_interior
from .sample_articles import write_samples
from .settings.load_save import IssueFolder, JournalFolder, read_json, write_json

PAGES = [("front_cover", "Front cover"), ("title_page", "Title page"), ("contents", "Contents"),
         ("article_first", "Article: first page"), ("article_next", "Article: next page"),
         ("back_cover", "Back cover")]


def _fingerprint(journal_folder: JournalFolder, issue_folder: IssueFolder, ids: list[str]) -> str:
    digest = hashlib.sha256()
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
    digest.update(b"preview-1")
    return digest.hexdigest()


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


def build_preview(journal_folder: JournalFolder, issue_folder: IssueFolder, work: Path,
                  progress: Callable[[str], None] | None = None, width_px: int = 560) -> dict[str, bytes]:
    """Return {page key: PNG} for the pages in PAGES that exist."""
    say = progress or (lambda message: None)
    settings = issue_folder.load()
    real = [a for a in issue_folder.load_articles(settings) if a.import_status == "ok"][:2]
    ids = [a.id for a in real]
    key = _fingerprint(journal_folder, issue_folder, ids)
    cache = work / "cache"
    if (cache / "key").is_file() and (cache / "key").read_text() == key:
        return {name: (cache / f"{name}.png").read_bytes() for name, _ in PAGES if (cache / f"{name}.png").is_file()}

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

    shutil.rmtree(cache, ignore_errors=True)
    cache.mkdir(parents=True)
    for name, data_png in images.items():
        (cache / f"{name}.png").write_bytes(data_png)
    (cache / "key").write_text(key)
    shutil.rmtree(root, ignore_errors=True)
    return images
