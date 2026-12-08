"""Adding submitted files to an issue (blueprint M2, M3).

A failing file never stops the others: it is added with an error status and
a clear message, so the editor sees it in the article list.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path
from typing import Callable

from ..analyzer.blocks import analyze_word, fill_details
from ..settings.defaults import PAPER_SIZES_MM
from ..settings.load_save import IssueFolder
from ..settings.models import MODE_JOURNAL, MODE_PDF, Article, Author, IssueSettings
from ..tools import libreoffice
from ..tools.ocr import make_searchable
from .docx_reader import clean_copy
from .pdf_reader import check_pdf
from .pdf_rebuild import extract_layout_pdf

WORD_TYPES = {".doc", ".docx", ".odt", ".rtf"}
PDF_TYPES = {".pdf"}
SUPPORTED = WORD_TYPES | PDF_TYPES


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def clean_word_path(issue: IssueFolder, article_id: str) -> Path:
    """The cleaned DOCX copy that everything else reads."""
    return issue.work / article_id / "clean.docx"


def article_text_path(issue: IssueFolder, article: Article) -> Path:
    """Editable working document for a Word article or a reconstructed PDF.

    A missing working copy of a Word article (for example after restoring an
    older backup that left the work folder out) is made again from the
    original file, exactly as at import.
    """
    if article.source_kind == "pdf" and article.extracted_file:
        return issue.path / article.extracted_file
    clean = clean_word_path(issue, article.id)
    original = issue.path / article.source_file if article.source_file else None
    if not clean.is_file() and original is not None and original.is_file() and article.source_kind == "word":
        work = issue.work / article.id
        work.mkdir(parents=True, exist_ok=True)
        docx_file = original
        if original.suffix.lower() != ".docx":
            converted = libreoffice.convert_one(original, "docx", work / "converted")
            docx_file = work / "converted.docx"
            shutil.move(str(converted), docx_file)
            shutil.rmtree(work / "converted", ignore_errors=True)
        clean_copy(docx_file, clean)
    return clean


def import_files(issue: IssueFolder, settings: IssueSettings, paths: list[Path],
                 progress: Callable[[int, int, str], None] | None = None) -> list[Article]:
    """Copy files into the issue, convert and analyse them. Returns the new articles."""
    articles: list[Article] = []
    total = len(paths)
    for number, source in enumerate(paths, 1):
        source = Path(source)
        if progress:
            progress(number, total, source.name)
        article = Article(id=issue.new_article_id(settings), source_name=source.name)
        settings.article_order.append(article.id)
        try:
            _import_one(issue, settings, source, article)
        except Exception as error:  # keep going with the other files
            article.import_status = "error"
            article.import_message = f"{type(error).__name__}: {error}"
            if not article.title:
                article.title = source.stem
        issue.save_article(article)
        issue.save(settings)
        articles.append(article)
    return articles


def _import_one(issue: IssueFolder, settings: IssueSettings, source: Path, article: Article) -> None:
    suffix = source.suffix.lower()
    if suffix not in SUPPORTED:
        raise ValueError(f"{suffix or 'This'} files are not supported. Use DOC, DOCX, ODT or PDF.")
    if not source.is_file() or source.stat().st_size == 0:
        raise ValueError("The file is empty.")

    copied = issue.copy_original(source, article.id)
    article.source_file = str(copied.relative_to(issue.path)).replace("\\", "/")
    article.source_hash = file_hash(copied)
    work = issue.work / article.id
    work.mkdir(parents=True, exist_ok=True)

    if suffix in PDF_TYPES:
        _import_pdf(settings, copied, article, work)
    else:
        _import_word(issue, settings, copied, article, work)


def _import_word(issue: IssueFolder, settings: IssueSettings, copied: Path, article: Article, work: Path) -> None:
    article.source_kind = "word"
    article.mode = MODE_JOURNAL
    if copied.suffix.lower() == ".docx":
        docx_file = copied
    else:
        # DOC and ODT are converted to DOCX first; the copy in originals/ stays as sent.
        converted = libreoffice.convert_one(copied, "docx", work / "converted")
        docx_file = work / "converted.docx"
        shutil.move(str(converted), docx_file)
        shutil.rmtree(work / "converted", ignore_errors=True)

    clean = clean_word_path(issue, article.id)
    tracked, comments = clean_copy(docx_file, clean)
    if tracked:
        article.warnings.append("Tracked changes were accepted in the working copy.")
    if comments:
        article.warnings.append("Comments were removed from the working copy.")

    article.blocks, article.flags, _ = analyze_word(clean)
    fill_details(article, clean)
    if article.flags:
        article.warnings.append(
            "Contains " + ", ".join(article.flags) + ": check these pages carefully after building."
        )
    limit = settings.export.abstract_word_limit
    if article.abstract and len(article.abstract.split()) > limit:
        article.warnings.append(f"Abstract has {len(article.abstract.split())} words (limit {limit}).")
    if not any(b.label == "title" for b in article.blocks):
        article.warnings.append("No title found. Mark it on the Review screen.")


def _import_pdf(settings: IssueSettings, copied: Path, article: Article, work: Path) -> None:
    article.source_kind = "pdf"
    article.mode = MODE_PDF
    report = check_pdf(copied)
    if not report.ok:
        if "no readable text" in report.problem.lower():
            article.pdf_text_status = "ocr_required"
            article.page_count = report.pages
            article.warnings.append("Scanned PDF detected. Use Review → Step 1 to OCR and reconstruct its text/layout.")
            return
        raise ValueError(report.problem)
    article.pdf_text_status = "ocr_required" if report.requires_ocr else "searchable"
    article.page_count = report.pages
    suggestions = report.suggestions
    article.title = suggestions.get("title", "")
    article.short_title = article.title if len(article.title) <= 60 else ""
    article.authors = [Author(name=n) for n in suggestions.get("authors", []) if n]
    article.abstract = suggestions.get("abstract", "")
    article.warnings.extend(report.warnings)
    article.warnings.append("PDF article: title, authors and abstract are only suggestions. Please check them.")
    if report.requires_ocr:
        article.warnings.append("Some pages need OCR. Use Review → Step 1 to OCR this PDF and reconstruct its layout.")
    target_width, _ = PAPER_SIZES_MM[settings.layout.page_size]
    if report.width_mm and abs(report.width_mm - target_width) > 2:
        factor = min(target_width / report.width_mm, 1.0)
        effective = report.body_pt * factor
        if effective and effective < settings.export.min_scaled_body_pt:
            article.warnings.append(
                f"The PDF is {report.width_mm:.0f} mm wide; on {settings.layout.page_size} its body text "
                f"would print at about {effective:.1f} pt (below {settings.export.min_scaled_body_pt:g} pt). "
                "Ask for the Word file if possible."
            )


def reanalyse(issue: IssueFolder, article: Article) -> None:
    """Label the Word article again from scratch (after the rules change)."""
    clean = article_text_path(issue, article)
    article.blocks, article.flags, _ = analyze_word(clean)
    fill_details(article, clean)


def prepare_pdf_text(issue: IssueFolder, settings: IssueSettings, article: Article,
                     progress: Callable[[str], None] | None = None) -> Article:
    """Stage 1: OCR if required, then reconstruct searchable PDF text/layout for review."""
    if article.source_kind != "pdf":
        raise ValueError("Choose a PDF article for text extraction.")
    source = issue.path / (article.processed_file or article.source_file)
    if article.pdf_text_status == "ocr_required":
        if progress:
            progress("OCR is reading the scanned PDF…")
        initial_report = check_pdf(source)
        ocr_copy = make_searchable(source, issue.work / article.id / "ocr-searchable.pdf",
                                   settings.layout.ocr_languages or "eng",
                                   force_ocr=bool(initial_report.pages_without_text))
        article.processed_file = str(ocr_copy.relative_to(issue.path)).replace("\\", "/")
        source = ocr_copy
        report = check_pdf(source)
        if not report.ok:
            raise ValueError(report.problem or "OCR did not produce readable text.")
        article.pdf_text_status = "ocr_complete"
        article.warnings.append("OCR text is available in a searchable working copy; the submitted PDF is unchanged.")
    elif article.pdf_text_status not in ("searchable", "ocr_complete", "extracted"):
        report = check_pdf(source)
        if not report.ok:
            raise ValueError(report.problem)
        article.pdf_text_status = "searchable"

    if progress:
        progress("Reconstructing text and page layout for review…")
    target = issue.work / article.id / "extracted-layout.docx"
    flags, warnings = extract_layout_pdf(source, target)
    article.extracted_file = str(target.relative_to(issue.path)).replace("\\", "/")
    article.pdf_text_status = "extracted"
    article.page_count = check_pdf(source).pages
    old_details = (article.title, list(article.authors), article.abstract, list(article.keywords), article.subtitle)
    article.blocks, detected_flags, _ = analyze_word(target)
    fill_details(article, target)
    article.title = old_details[0] or article.title
    article.authors = old_details[1] or article.authors
    article.abstract = old_details[2] or article.abstract
    article.keywords = old_details[3] or article.keywords
    article.subtitle = old_details[4] or article.subtitle
    article.flags = sorted(set(flags + detected_flags))
    article.warnings.extend(w for w in warnings if w not in article.warnings)
    article.warnings.append("PDF text/layout draft created. Compare it with the original before applying issue style.")
    issue.save_article(article)
    return article
