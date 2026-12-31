"""Build a single consistently sized PDF from book matter and chapters."""
from __future__ import annotations

import io
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pikepdf
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from ..assembler.numbering import to_roman
from ..cover.logo import add_logo
from ..pdfops import bookmarks
from ..pdfops.merge import assemble, save
from ..pdfops.pages import fit_to_content_box, fit_to_size, mm as points_mm
from ..pdfops.shaped import Deferred, place
from ..pdfops.stamp import SANS, SERIF, printable, register_fonts
from ..settings.load_save import safe_name
from ..tools import libreoffice
from . import matter
from .layout import TRIM_SIZES_MM, trim_size_mm
from .matter import indic_font
from .models import Book
from .press import book_covers, press_files
from .storage import BookFolder


_font_cache: dict[tuple[str, str], str] = {}


def _font(family: str, style: str = "Regular") -> str:
    """Resolve the selected family for ReportLab, falling back to bundled fonts."""
    register_fonts()
    family = family.strip() or "Liberation Serif"
    key = (family.casefold(), style.casefold())
    if key in _font_cache:
        return _font_cache[key]
    fallback = SANS if "sans" in family.casefold() else SERIF
    resolved = fallback
    try:
        result = subprocess.run(["fc-match", "-f", "%{file}", f"{family}:style={style}"],
                                capture_output=True, text=True, timeout=3, check=False)
        path = Path(result.stdout.strip())
        if result.returncode == 0 and path.is_file() and path.suffix.lower() == ".ttf":
            name = "JIB-Book-" + re.sub(r"\W+", "-", family + "-" + style).strip("-")
            if name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(name, str(path)))
            resolved = name
    except (OSError, subprocess.SubprocessError):
        pass
    except Exception:
        # A system font may be an unsupported outline format despite its suffix.
        pass
    pdfmetrics.registerFontFamily(resolved, normal=resolved, bold=resolved,
                                  italic=resolved, boldItalic=resolved)
    _font_cache[key] = resolved
    return resolved


def _style_word_chapter(source: Path, output: Path, book: Book, verso: bool = False) -> Path:
    """Set page geometry and common typography in an editable chapter source.

    verso: the chapter begins on a left-hand page, so its first page has the outside margin at the left.
    """
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    from docx.text.paragraph import Paragraph
    from ..builder.word_layout import (
        _framed_text_paragraphs, _scale_framed_paragraph,
        fit_content_to_page, preserve_structured_alignment, set_run_font, set_style_font,
    )

    indic = indic_font(book)

    doc = Document(source)
    width, height = trim_size_mm(book.trim_size)
    first_section = doc.sections[0] if doc.sections else None
    source_scale = 1.0
    source_width_scale = source_height_scale = 1.0
    if first_section and first_section.page_width and first_section.page_height:
        source_width, source_height = first_section.page_width.mm, first_section.page_height.mm
        target_width, target_height = (height, width) if source_width > source_height else (width, height)
        if source_width > 0 and source_height > 0:
            source_scale = min(1.0, target_width / source_width, target_height / source_height)
            source_content_width = source_width - first_section.left_margin.mm - first_section.right_margin.mm
            source_content_height = source_height - first_section.top_margin.mm - first_section.bottom_margin.mm
            target_content_width = width - book.margin_inside_mm - book.margin_outside_mm
            target_content_height = height - book.margin_top_mm - book.margin_bottom_mm
            if source_content_width > 0:
                source_width_scale = min(1.0, target_content_width / source_content_width)
            if source_content_height > 0:
                source_height_scale = min(1.0, target_content_height / source_content_height)
            # Rounded callout borders can be a little wider than the source
            # text area. Use the actual fitted border scale for its QR image,
            # positioned contents and text so they remain in proportion.
            framed_tag = "{http://schemas.microsoft.com/office/word/2010/wordprocessingShape}wsp"
            for anchor in doc.element.body.iter(qn("wp:anchor")):
                if not any(True for _ in anchor.iter(framed_tag)):
                    continue
                extent = anchor.find(qn("wp:extent"))
                if extent is None:
                    continue
                frame_width = int(extent.get("cx", "0"))
                frame_height = int(extent.get("cy", "0"))
                if frame_width > 0 and frame_height > 0:
                    frame_scale = min(int(Mm(target_content_width)) / frame_width,
                                      int(Mm(target_content_height)) / frame_height, 1.0)
                    source_scale = min(source_scale, frame_scale)
            source_width_scale = min(source_width_scale, source_scale)
    for section in doc.sections:
        section.page_width = Mm(width)
        section.page_height = Mm(height)
        section.top_margin = Mm(book.margin_top_mm)
        section.bottom_margin = Mm(book.margin_bottom_mm)
        section.left_margin = Mm(book.margin_outside_mm if verso else book.margin_inside_mm)
        section.right_margin = Mm(book.margin_inside_mm if verso else book.margin_outside_mm)
        for tag in ("w:headerReference", "w:footerReference", "w:titlePg"):
            for element in section._sectPr.findall(qn(tag)):
                section._sectPr.remove(element)
    from docx.oxml import OxmlElement
    if doc.settings.element.find(qn("w:mirrorMargins")) is None:
        doc.settings.element.append(OxmlElement("w:mirrorMargins"))
    fit_content_to_page(doc, width, height, book.margin_top_mm, book.margin_bottom_mm,
                        book.margin_inside_mm, book.margin_outside_mm, source_scale,
                        source_width_scale, source_height_scale)
    alignments = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                  "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
    body_alignment = alignments.get(book.paragraph_alignment, WD_ALIGN_PARAGRAPH.JUSTIFY)
    framed_text = _framed_text_paragraphs(doc)
    for element in doc.element.body.iter(qn("w:p")):
        paragraph = Paragraph(element, doc._body)
        try:
            style_name = paragraph.style.name.lower()
        except (AttributeError, KeyError):
            style_name = "normal"
        is_title = style_name == "title"
        is_heading = style_name.startswith("heading")
        original_alignment = paragraph.alignment
        if element in framed_text:
            # These paragraphs sit below a floating border shape. Preserve
            # their indents and alignment, scale explicit formatting, and let
            # inherited body text use the selected book font and size.
            _scale_framed_paragraph(paragraph, source_scale)
            continue
        structured = preserve_structured_alignment(paragraph)
        family = book.heading_font if is_heading or is_title else book.body_font
        size = book.title_font_size if is_title else book.heading_font_size if is_heading else book.body_font_size
        fmt = paragraph.paragraph_format
        if not structured:
            fmt.left_indent = None
            fmt.right_indent = None
            fmt.first_line_indent = None
            fmt.space_after = Pt(book.paragraph_space_after_pt)
            fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            fmt.line_spacing = Pt(book.heading_font_size * 1.25 if is_heading else book.line_spacing_pt)
        has_drawing = bool(element.xpath(".//w:drawing"))
        if has_drawing:
            fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
        if is_title or (has_drawing and not paragraph.text.strip()):
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif is_heading:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        elif has_drawing and original_alignment not in (
            WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT
        ):
            # Keep body paragraphs justified when they wrap beside a floating
            # picture; Word will justify each line to the available text width.
            paragraph.alignment = body_alignment
        elif structured:
            paragraph.alignment = original_alignment if original_alignment in (
                WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT,
                WD_ALIGN_PARAGRAPH.JUSTIFY,
            ) else WD_ALIGN_PARAGRAPH.LEFT
        else:
            paragraph.alignment = body_alignment
        if has_drawing and not paragraph.text.strip():
            fmt.space_before = Pt(6)                  # keep the picture clear of the line above
        for run in paragraph.runs:
            set_run_font(run, family, size, indic)    # Latin, Malayalam and Devanagari alike
            if is_heading or is_title:
                run.font.color.rgb = RGBColor(0, 0, 0)
    # Apply the base font after preserving explicit callout formatting.
    normal = doc.styles["Normal"]
    set_style_font(normal, book.body_font, book.body_font_size, indic)
    normal.paragraph_format.line_spacing = Pt(book.line_spacing_pt)
    output.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output)
    return output


def _chapter_pdf(folder: BookFolder, chapter, book: Book,
                 first_page_number: int = 1) -> tuple[Path, int]:
    source = folder.path / chapter.source_file
    if not source.is_file():
        raise FileNotFoundError(f"Chapter source is missing: {chapter.source_file}")
    outdir = folder.work / "chapters"
    outdir.mkdir(parents=True, exist_ok=True)
    fitted = outdir / f"{chapter.id}_book_pages.pdf"
    width_mm, height_mm = trim_size_mm(book.trim_size)
    if source.suffix.lower() == ".pdf":
        count = fit_to_content_box(source, fitted, width_mm, height_mm,
                                   book.margin_top_mm, book.margin_bottom_mm,
                                   book.margin_inside_mm, book.margin_outside_mm,
                                   first_page_number)
        return fitted, count

    word_source = source if source.suffix.lower() == ".docx" else libreoffice.convert_one(source, "docx", outdir)
    styled = _style_word_chapter(word_source, outdir / f"{chapter.id}_styled.docx", book,
                                 verso=first_page_number % 2 == 0)
    produced = libreoffice.convert_one(styled, "pdf", outdir)
    count = fit_to_size(produced, fitted, width_mm, height_mm)
    return fitted, count


def _chapter_page_labels(matter_pages: int, chapters, insert_blanks: bool) -> dict[str, str]:
    """The Arabic first-page number of each chapter. The first chapter is page 1, on a right-hand
    page; blank pages are counted, so odd numbers are always on right-hand pages."""
    labels = {}
    page = 1
    for chapter, _path, count in chapters:
        if insert_blanks and page % 2 == 0:
            page += 1
        labels[chapter.id] = str(page)
        page += count
    return labels


def _fit_header(c: canvas.Canvas, text: str, font: str, size: float, max_width: float) -> str:
    if c.stringWidth(text, font, size) <= max_width:
        return text
    while text and c.stringWidth(text + "…", font, size) > max_width:
        text = text[:-1]
    return text.rstrip() + "…"


def _stamp_book_pdf(target: Path, book: Book, headers: list[str], numbers: list[str]) -> None:
    """Overlay book page numbers and alternating title/chapter running heads."""
    width_mm, height_mm = trim_size_mm(book.trim_size)
    width, height = points_mm(width_mm), points_mm(height_mm)
    font = _font(book.body_font)
    size = 8
    buffer = io.BytesIO()
    deferred: list[Deferred] = []
    c = canvas.Canvas(buffer, pagesize=(width, height))
    for index, (header, number) in enumerate(zip(headers, numbers), 1):
        c.setPageSize((width, height))
        recto = index % 2 == 1
        inside = points_mm(book.margin_inside_mm)
        outside = points_mm(book.margin_outside_mm)
        left = inside if recto else outside
        right = width - (outside if recto else inside)
        header_y = height - max(8, book.margin_top_mm - 8) * mm
        number_y = max(6, book.margin_bottom_mm - 11) * mm
        c.setFillColor(colors.black)
        if book.show_running_headers and header:
            if printable(header):
                text = _fit_header(c, header, font, size, right - left)
                c.setFont(font, size)
                if recto:
                    c.drawRightString(right, header_y, text)
                else:
                    c.drawString(left, header_y, text)
            else:             # Malayalam or Devanagari: typeset by LibreOffice, which shapes the letters
                deferred.append(Deferred(index - 1, header, size, False, right if recto else left, header_y,
                                         "right" if recto else "left", right - left))
            c.setLineWidth(0.3)
            c.line(left, header_y - 2.5, right, header_y - 2.5)
        if book.show_page_numbers and number:
            c.setFont(font, 9)
            if book.page_number_position == "center":
                c.drawCentredString((left + right) / 2, number_y, number)
            elif recto:
                c.drawRightString(right, number_y, number)
            else:
                c.drawString(left, number_y, number)
        c.showPage()
    c.save()
    overlay = pikepdf.Pdf.open(io.BytesIO(buffer.getvalue()))
    intermediate = target.with_name(target.stem + "_numbered.pdf")
    intermediate.unlink(missing_ok=True)
    with pikepdf.Pdf.open(target) as pdf:
        for page, stamp in zip(pdf.pages, overlay.pages):
            page.add_overlay(stamp)
        kept = place(pdf, deferred, "Liberation Serif", indic_font(book))
        pdf.save(intermediate)
        for opened in kept:
            opened.close()
    overlay.close()
    intermediate.replace(target)


@dataclass
class BookResult:
    pdf: Path                                       # the book for reading on screen, with its covers
    files: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class _Run:
    """One run of pages in the finished book."""

    key: str
    title: str
    path: Path | None                               # None: one blank page
    count: int
    first: int                                      # physical page number of its first page
    kind: str                                       # front, chapter, back or blank


def _page_count(path: Path) -> int:
    with pikepdf.Pdf.open(path) as pdf:
        return len(pdf.pages)


def _sequence(front, chapters, back, insert_blanks: bool) -> list[_Run]:
    """Lay the parts out one after another. The title page, the first chapter and, when chapters
    start on right-hand pages, every other part begins on an odd page."""
    runs: list[_Run] = []
    page = 1

    def add(key, title, path, count, kind, right):
        nonlocal page
        if right and page % 2 == 0:
            runs.append(_Run(key, "", None, 1, page, "blank"))
            page += 1
        runs.append(_Run(key, title, path, count, page, kind))
        page += count

    for part, path, count in front:
        add(part.key, part.title, path, count, "front", part.starts_right and insert_blanks)
    for number, (chapter, path, count) in enumerate(chapters):
        add(chapter.id, chapter.title, path, count, "chapter", insert_blanks or number == 0)
    for part, path, count in back:
        add(part.key, part.title, path, count, "back", insert_blanks)
    return runs


def export_book_files(folder: BookFolder, progress=None) -> BookResult:
    """Make the book PDF and, when asked for, its print pages and cover."""
    say = progress or (lambda message: None)
    book = folder.load()
    if not book.title.strip():
        raise ValueError("Enter a book title before exporting.")
    selected = [chapter for chapter in book.chapters if chapter.include]
    if not selected:
        raise ValueError("Add at least one chapter and mark it for inclusion.")
    if book.trim_size not in TRIM_SIZES_MM:
        book.trim_size = "A5"
    width_mm, height_mm = trim_size_mm(book.trim_size)

    # Page numbers depend on the page counts, and the margins of a part on the side it starts on, so
    # the book's own pages are made once to count them and again when everything has its place.
    say("Creating the front matter, contents and end matter")
    page_labels: dict[str, str] = {row.key: "000" for row in matter.contents_rows(book)}
    front_parts = matter.front_parts(book, lambda: page_labels)
    back_parts = matter.back_parts(book)
    work = folder.work / "_matter"
    verso = {"details"}

    def matter_pages():
        done = matter.render(front_parts + back_parts, book, work, verso)
        return ([(p, done[f"matter_{p.key}"], _page_count(done[f"matter_{p.key}"])) for p in front_parts],
                [(p, done[f"matter_{p.key}"], _page_count(done[f"matter_{p.key}"])) for p in back_parts])

    front, back = matter_pages()
    front_end = _sequence(front, [], [], book.insert_blank_pages)
    first_chapter = front_end[-1].first + front_end[-1].count
    physical = first_chapter + (1 if first_chapter % 2 == 0 else 0)
    chapters = []
    for number, chapter in enumerate(selected, 1):
        if book.insert_blank_pages and physical % 2 == 0:
            physical += 1
        say(f"Preparing chapter {number} of {len(selected)}: {chapter.title}")
        path, count = _chapter_pdf(folder, chapter, book, physical)
        chapters.append((chapter, path, count))
        physical += count

    for _ in range(3):
        runs = _sequence(front, chapters, back, book.insert_blank_pages)
        body_start = next(r.first for r in runs if r.kind == "chapter")
        labels = {r.key: to_roman(r.first) if r.kind == "front" else str(r.first - body_start + 1)
                  for r in runs if r.kind != "blank"}
        now_verso = {r.key for r in runs if r.kind in ("front", "back") and r.first % 2 == 0}
        if labels == page_labels and now_verso == verso:
            break
        page_labels.clear()
        page_labels.update(labels)
        verso = now_verso
        say("Making the contents list with page numbers")
        front, back = matter_pages()

    if book.logo_image and (folder.path / "assets" / book.logo_image).is_file():
        title_pdf = front[0][1]
        logo_pdf = folder.work / "book_title_logo.pdf"
        add_logo(title_pdf, folder.path / "assets" / book.logo_image, logo_pdf,
                 points_mm(width_mm), points_mm(height_mm), book.logo_position)
        logo_pdf.replace(title_pdf)

    say("Combining pages into the book PDF")
    runs = _sequence(front, chapters, back, book.insert_blank_pages)
    items, headers, numbers, pdf_labels, marks = [], [], [], [], []
    for run in runs:
        if run.kind != "blank":
            marks.append((run.title or run.key, len(items), []))
        for k in range(run.count):
            physical = run.first + k
            blank = run.path is None
            items.append((run.path, k))
            in_front = physical < body_start
            number = to_roman(physical) if in_front else str(physical - body_start + 1)
            pdf_labels.append(("r", physical, "") if in_front else ("D", physical - body_start + 1, ""))
            numbers.append("" if blank or physical == 1 else number)
            opening = k == 0 or blank or in_front
            headers.append("" if opening else run.title if physical % 2 == 1 else book.title)
    name = safe_name(book.title, 60)
    interior = folder.work / "book_interior.pdf"
    assembled, sources = assemble(items, width_mm, height_mm)
    try:
        save(assembled, interior)
    finally:
        sources.close()
    _stamp_book_pdf(interior, book, headers, numbers)

    say("Making the cover")
    covers = book_covers(folder, book)
    result = BookResult(folder.output / f"{name}.pdf", notes=list(covers.notes))
    names = [c.name for c in book.contributors if c.name]
    isbn = book.isbn_ebook or book.isbn_print
    with pikepdf.Pdf.open(interior) as pdf, pikepdf.Pdf.open(covers.front) as cover, \
            pikepdf.Pdf.open(covers.back) as back_cover:
        pdf.pages.insert(0, cover.pages[0])
        pdf.pages.append(back_cover.pages[0])
        bookmarks.set_page_labels(pdf, [("", None, "Cover")] + pdf_labels + [("", None, "Back cover")])
        bookmarks.add_bookmarks(pdf, [("Cover", 0, [])] + [(t, n + 1, c) for t, n, c in marks])
        bookmarks.set_metadata(pdf, book.title, "; ".join(names), book.subject,
                               ", ".join(x for x in (book.language, book.subject, f"ISBN {isbn}" if isbn else "") if x),
                               "ml-IN" if matter.book_language(book) == "ml" else "")
        save(pdf, result.pdf)
    result.files.append(result.pdf)
    if book.make_print_files:
        files, notes = press_files(folder, book, interior, covers, name, say)
        result.files += files
        result.notes += notes
    return result


def export_book(folder: BookFolder, progress=None) -> Path:
    """Export the book; returns the PDF for reading (print files are in output/print)."""
    return export_book_files(folder, progress).pdf
