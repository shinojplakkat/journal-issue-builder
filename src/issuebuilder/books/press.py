"""A book's cover, spine and files for the press, made with the journal's cover and print code."""

from __future__ import annotations

import shutil
from pathlib import Path

import pikepdf

from ..assembler.blank_pages import required_total
from ..cover import wrap
from ..cover.styles import build_covers
from ..outputs import calibration, printing
from ..pdfops import grayscale, imposition
from ..pdfops.pages import mm
from ..settings.defaults import PAPER_SIZES_MM, SHEET_FOR_BOOKLET
from ..settings.models import GLUE, IssueSettings, JournalSettings
from .matter import book_language, book_layout, by_line, label, lead_names
from .models import Book
from .storage import BookFolder


def as_journal(book: Book) -> tuple[JournalSettings, IssueSettings]:
    """The book described in the terms of the cover code: title, subtitle, names, publisher, ISBN."""
    journal = JournalSettings(
        title=book.title, short_title=book.title, publisher=book.publisher, address=book.publisher_address,
        website="", email="", print_issn="", e_issn="", aims_scope="", notes_for_authors="",
        cover_tagline=book.subtitle, back_cover_text=book.back_cover_text, cover_style=book.cover_style,
        design_primary_color=book.cover_color, design_accent_color=book.cover_accent_color,
        cover_title_font=book.heading_font, back_design="style",
        cover_parts={"front_issue": False, "front_contents": False, "back_contents": False, "back_notes": False,
                     "front_issn": False},
        spine_style=book.spine_style, spine_show_logo=book.spine_show_logo, language=book_language(book))
    # Read by settings.issn.issn_line and settings.labels.label.
    journal.identifier_line = f"ISBN {book.isbn_print or book.isbn_ebook}" if book.isbn_print or book.isbn_ebook else ""
    journal.label_overrides = {"about_journal": label(book, "about_book"), "aims_scope": label(book, "about_book")}
    issue = IssueSettings(title=by_line(book), year=book.publication_year, language=book_language(book),
                          layout=book_layout(book))
    names = lead_names(book)[0]
    issue.cover.spine_text = book.spine_text.strip() or "   •   ".join(
        x for x in (book.title, ", ".join(names) if len(names) <= 2 else "") if x)
    p = issue.printing
    p.binding_mode, p.paper_gsm, p.paper_type, p.cover_gsm = book.binding, book.paper_gsm, book.paper_type, book.cover_gsm
    p.bleed_mm, p.measured_stack_mm = book.bleed_mm, book.measured_stack_mm
    issue.export.cover_sheet = book.cover_sheet
    return journal, issue


def _asset(folder: BookFolder, name: str) -> Path | None:
    path = folder.path / "assets" / name if name else None
    return path if path is not None and path.is_file() else None


def book_covers(folder: BookFolder, book: Book) -> wrap.CoverPages:
    journal, issue = as_journal(book)
    work = folder.work / "_cover"
    logo = _asset(folder, book.logo_image)
    front, back, notes = build_covers(journal.cover_style, journal, issue, [], work,
                                      _asset(folder, book.cover_front_image), _asset(folder, book.cover_back_image), logo)
    return wrap.CoverPages(front, back, work / "front_base.pdf", work / "back_base.pdf",
                           [_book_words(n) for n in notes], logo)


def cover_preview(folder: BookFolder, book: Book, pages: int) -> bytes:
    """A PNG of the whole cover (back, spine, front) or, for staples, of the folded cover sheet."""
    import io

    import pypdfium2 as pdfium

    journal, issue = as_journal(book)
    covers = book_covers(folder, book)
    out = folder.work / "_cover_preview"
    shutil.rmtree(out, ignore_errors=True)
    if book.binding == GLUE:
        issue.export.cover_sheet, issue.printing.bleed_mm = "exact", 0
        path = wrap.glue_cover(covers, journal, issue, pages, out, "cover")[0][0]
    else:
        path = out / "cover.pdf"
        wrap.staple_cover(covers, issue, path)
    document = pdfium.PdfDocument(str(path))
    try:
        image = document[0].render(scale=1.4).to_pil().convert("RGB")
    finally:
        document.close()
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


def _book_words(note: str) -> str:
    return (note.replace("journal details", "book details")
            .replace("(Design screen → Spine, or the issue's own spine text)", "(Books → Cover and print → Spine text)")
            .replace("on the Cover and print screen", "on the book's Cover and print tab"))


def thickness(book: Book, pages: int) -> dict:
    """Spine and cover figures for the screen."""
    _journal, issue = as_journal(book)
    figures = wrap.journal_thickness(issue, pages)
    figures["wrap"] = wrap.wrap_size(book.trim_size, pages, wrap.physical(issue),
                                     measured_stack_mm=book.measured_stack_mm or None)
    figures["sheet"] = wrap.cover_sheet(figures["wrap"], issue)
    return figures


def press_files(folder: BookFolder, book: Book, interior: Path, covers: wrap.CoverPages, name: str,
                say=lambda m: None) -> tuple[list[Path], list[str]]:
    """The print interior and cover for the book's binding, in output/print."""
    journal, issue = as_journal(book)
    size, mode = book.trim_size, book.binding
    width, height = PAPER_SIZES_MM[size]
    out = folder.output / "print"
    old = folder.output / "_old_files" / "print"
    if out.is_dir() and any(out.iterdir()):
        shutil.rmtree(old, ignore_errors=True)
        old.mkdir(parents=True)
        for path in out.iterdir():
            try:
                shutil.move(str(path), str(old / path.name))
            except OSError:
                pass                              # open in a viewer: overwritten below
    out.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    say("Making the print pages")
    with pikepdf.open(interior) as pdf:
        for _ in range(required_total(len(pdf.pages), mode) - len(pdf.pages)):
            pdf.add_blank_page(page_size=(mm(width), mm(height)))
        total = len(pdf.pages)
        if mode == GLUE:
            paper = size
            target = out / f"{name}_print_interior_glue_{size}_{total}pages.pdf"
            pdf.save(target)
            notes.append(f"Glue binding: {total} pages in reading order, duplex (long-edge flip), 100% scale.")
        else:
            paper = SHEET_FOR_BOOKLET[size]
            target = out / f"{name}_print_interior_staple_{size}-booklet-on-{paper}_{total}pages.pdf"
            imposed = imposition.impose_pdf(pdf, size, PAPER_SIZES_MM, paper)
            imposed.save(target)
            imposed.close()
            notes.append(f"Staples: {total} pages on {total // 4} {paper} sheets, duplex (short-edge flip), 100% scale. "
                         "Fold the stack in the middle and staple on the fold.")
            if total > issue.printing.stapled_page_warning:
                notes.append(f"{total} pages may be too thick for an ordinary stapler; glue binding suits this book better.")
    if book.grayscale_interior:
        gray = target.with_name(target.stem + "_grayscale.pdf")
        ok, message = grayscale.convert(target, gray)
        if ok:
            gray.replace(target)
        else:
            notes.append(message)
    files = [target]
    say("Making the print cover")
    if mode == GLUE:
        made, cover_notes, spine = wrap.glue_cover(covers, journal, issue, total, out, name)
        files += made
        notes.append(f"Spine width {spine.spine_mm:g} mm for {total} pages.")
    else:
        cover = out / f"{name}_cover_staple_fold_sheet.pdf"
        cover_notes = wrap.staple_cover(covers, issue, cover)
        files.append(cover)
    notes += [_book_words(n) for n in cover_notes]
    say("Making calibration sheets")
    papers = [(paper if paper in calibration.SHEETS else "A3", False), ("A3", True)] if mode == GLUE else [(paper, True)]
    for sheet, landscape in papers:
        target = out / f"calibration_{sheet}{'_landscape' if landscape else ''}.pdf"
        calibration.calibration_sheet(sheet, target, issue.printing.unprintable_edge_mm, landscape, True,
                                      printing.flip_edge_for("staple" if landscape else GLUE, issue.printing, sheet))
        files.append(target)
    return files, notes


__all__ = ["as_journal", "book_covers", "press_files", "cover_preview", "thickness"]
