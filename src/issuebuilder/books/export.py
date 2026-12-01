"""Build a single consistently sized PDF from book matter and chapters."""
from __future__ import annotations

import io
import re
import subprocess
from pathlib import Path
from xml.sax.saxutils import escape

import pikepdf
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import BaseDocTemplate, Frame, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle

from ..cover.logo import add_logo
from ..assembler.numbering import to_roman
from ..pdfops.bookmarks import update_metadata_file
from ..pdfops.merge import concatenate
from ..pdfops.pages import fit_to_content_box, fit_to_size, mm as points_mm
from ..pdfops.stamp import SANS, SERIF, register_fonts
from ..tools import libreoffice
from .layout import trim_size_mm
from .models import Book
from .storage import BookFolder


def _safe(text: str) -> str:
    return escape(text or "").replace("\n", "<br/>")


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


def _styles(book: Book):
    base = getSampleStyleSheet()
    body_font = _font(book.body_font)
    heading_font = _font(book.heading_font)
    alignment = {"left": TA_LEFT, "center": TA_CENTER, "right": TA_RIGHT, "justify": TA_JUSTIFY}.get(
        book.paragraph_alignment, TA_JUSTIFY)
    return {
        "title": ParagraphStyle("BookTitle", parent=base["Title"], fontName=heading_font,
                                fontSize=book.title_font_size, leading=book.title_font_size * 1.28,
                                alignment=TA_CENTER, spaceAfter=12),
        "subtitle": ParagraphStyle("BookSubtitle", parent=base["Normal"], fontName=body_font,
                                    fontSize=book.body_font_size + 2, leading=book.line_spacing_pt + 4,
                                    alignment=TA_CENTER, spaceAfter=20),
        "heading": ParagraphStyle("BookHeading", parent=base["Heading1"], fontName=heading_font,
                                   fontSize=book.heading_font_size, leading=book.heading_font_size * 1.25,
                                   alignment=TA_CENTER, spaceAfter=16),
        "body": ParagraphStyle("BookMatter", parent=base["BodyText"], fontName=body_font,
                                fontSize=book.body_font_size, leading=book.line_spacing_pt,
                                alignment=alignment, spaceAfter=book.paragraph_space_after_pt),
        "small": ParagraphStyle("BookSmall", parent=base["BodyText"], fontName=body_font,
                                 fontSize=max(8, book.body_font_size - 2),
                                 leading=max(10, book.line_spacing_pt - 2), alignment=TA_LEFT),
    }


def _matter_pdf(folder: BookFolder, book: Book, chapter_pages: dict[str, str] | None = None) -> Path:
    width_mm, height_mm = trim_size_mm(book.trim_size)
    size = (width_mm * mm, height_mm * mm)
    path = folder.work / "book_front_back_matter.pdf"
    styles = _styles(book)
    story = [Spacer(1, 45 * mm), Paragraph(_safe(book.title), styles["title"])]
    if book.subtitle:
        story.append(Paragraph(_safe(book.subtitle), styles["subtitle"]))
    editors = [c.name for c in book.contributors if c.role.lower() == "editor"]
    authors = [c.name for c in book.contributors if c.role.lower() == "author"]
    names = editors or authors
    if names:
        story += [Spacer(1, 12 * mm), Paragraph(_safe(", ".join(names)), styles["subtitle"])]
    story += [Spacer(1, 30 * mm), Paragraph(_safe(book.publisher), styles["body"]),
              Paragraph(_safe(book.publication_place), styles["body"]),
              Paragraph(str(book.publication_year), styles["body"]), PageBreak()]

    copyright_lines = [f"ISBN (Print): {book.isbn_print}" if book.isbn_print else "",
                       f"ISBN (Digital): {book.isbn_ebook}" if book.isbn_ebook else "",
                       book.edition,
                       f"© {book.copyright_year} {book.copyright_holder}" if book.copyright_holder else "",
                       book.copyright_statement, book.publisher, book.publisher_address]
    story.append(Paragraph("Publication Details", styles["heading"]))
    story += [Paragraph(_safe(line), styles["small"]) for line in copyright_lines if line]
    story.append(PageBreak())

    if book.dedication:
        story += [Spacer(1, 55 * mm), Paragraph(_safe(book.dedication), styles["body"]), PageBreak()]
    if book.epigraph:
        story += [Spacer(1, 45 * mm), Paragraph(_safe(book.epigraph), styles["body"]), PageBreak()]
    for heading, value in (("Foreword", book.foreword), ("Preface", book.preface),
                           ("Acknowledgements", book.acknowledgements), ("Introduction", book.introduction)):
        if value.strip():
            story.extend([Paragraph(heading, styles["heading"]), Paragraph(_safe(value), styles["body"]), PageBreak()])

    included = [ch for ch in book.chapters if ch.include]
    story.append(Paragraph("Contents", styles["heading"]))
    rows = [[Paragraph("<b>No.</b>", styles["small"]),
             Paragraph("<b>Chapter title and contributors</b>", styles["small"]),
             Paragraph("<b>Page</b>", styles["small"])]]
    for index, chapter in enumerate(included, 1):
        byline = ", ".join(chapter.authors)
        rows.append([Paragraph(str(index), styles["small"]),
                     Paragraph(_safe(chapter.title) + ("<br/>" + _safe(byline) if byline else ""), styles["small"]),
                     Paragraph(_safe((chapter_pages or {}).get(chapter.id, "")), styles["small"])])
    table_width = size[0] - (book.margin_inside_mm + book.margin_outside_mm) * mm
    table = Table(rows, colWidths=[12 * mm, table_width - 28 * mm, 16 * mm], repeatRows=1)
    table.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, 0), .6, colors.black),
                               ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("ALIGN", (2, 1), (2, -1), "RIGHT"),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                               ("TOPPADDING", (0, 0), (-1, -1), 7)]))
    story += [table, PageBreak()]

    people = [c for c in book.contributors if c.name]
    if people:
        story.append(Paragraph("Contributors", styles["heading"]))
        for person in people:
            line = f"<b>{_safe(person.name)}</b> — {_safe(person.role)}"
            if person.affiliation:
                line += "<br/>" + _safe(person.affiliation)
            if person.biography:
                line += "<br/>" + _safe(person.biography)
            story.append(Paragraph(line, styles["body"]))
        story.append(PageBreak())
    for heading, value in (("Appendices", book.appendices), ("Glossary", book.glossary),
                           ("Bibliography", book.bibliography), ("Index", book.index_note)):
        if value.strip():
            story.extend([Paragraph(heading, styles["heading"]), Paragraph(_safe(value), styles["body"]), PageBreak()])

    left = book.margin_inside_mm * mm
    right = book.margin_outside_mm * mm
    doc = BaseDocTemplate(str(path), pagesize=size, leftMargin=left, rightMargin=right,
                          topMargin=book.margin_top_mm * mm, bottomMargin=book.margin_bottom_mm * mm,
                          title=book.title, author=", ".join(names))
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="normal")
    doc.addPageTemplates([PageTemplate(id="book", frames=[frame])])
    doc.build(story)
    return path


def _style_word_chapter(source: Path, output: Path, book: Book) -> Path:
    """Set page geometry and common typography in an editable chapter source."""
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt
    from docx.text.paragraph import Paragraph
    from ..builder.word_layout import (
        _framed_text_paragraphs, _scale_framed_paragraph,
        fit_content_to_page, preserve_structured_alignment,
    )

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
        section.left_margin = Mm(book.margin_inside_mm)
        section.right_margin = Mm(book.margin_outside_mm)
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
        for run in paragraph.runs:
            run.font.name = family
            run.font.size = Pt(size)
    # Apply the base font after preserving explicit callout formatting.
    normal = doc.styles["Normal"]
    normal.font.name = book.body_font
    normal.font.size = Pt(book.body_font_size)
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
    styled = _style_word_chapter(word_source, outdir / f"{chapter.id}_styled.docx", book)
    produced = libreoffice.convert_one(styled, "pdf", outdir)
    count = fit_to_size(produced, fitted, width_mm, height_mm)
    return fitted, count


def _chapter_page_labels(matter_pages: int, chapters, insert_blanks: bool) -> dict[str, str]:
    """Return the Arabic first-page number for each chapter after front matter."""
    physical_pages = matter_pages
    body_pages = 0
    has_chapter_started = False
    labels = {}
    for chapter, _path, count in chapters:
        if insert_blanks and physical_pages % 2 == 1:
            physical_pages += 1
        labels[chapter.id] = str(body_pages + 1)
        physical_pages += count
        body_pages += count
        has_chapter_started = True
    return labels


def _fit_header(c: canvas.Canvas, text: str, font: str, size: float, max_width: float) -> str:
    while text and c.stringWidth(text, font, size) > max_width:
        text = text[:-1]
    return text.rstrip()


def _stamp_book_pdf(target: Path, book: Book, headers: list[str], numbers: list[str]) -> None:
    """Overlay book page numbers and alternating title/chapter running heads."""
    width_mm, height_mm = trim_size_mm(book.trim_size)
    width, height = points_mm(width_mm), points_mm(height_mm)
    font = _font(book.body_font)
    size = 8
    buffer = io.BytesIO()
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
            text = _fit_header(c, header, font, size, right - left)
            c.setFont(font, size)
            if recto:
                c.drawRightString(right, header_y, text)
            else:
                c.drawString(left, header_y, text)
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
        pdf.save(intermediate)
    overlay.close()
    intermediate.replace(target)


def export_book(folder: BookFolder, progress=None) -> Path:
    """Export front matter and all selected chapters into one consistently sized PDF."""
    say = progress or (lambda message: None)
    book = folder.load()
    if not book.title.strip():
        raise ValueError("Enter a book title before exporting.")
    selected = [chapter for chapter in book.chapters if chapter.include]
    if not selected:
        raise ValueError("Add at least one chapter and mark it for inclusion.")
    width_mm, height_mm = trim_size_mm(book.trim_size)
    say("Preparing chapter pages")
    say("Creating book front matter and contents")
    # The PDF chapter fitter needs the chapter's physical parity to choose
    # inside/outside margins.  Matter page count is independent of chapter
    # geometry, so establish it before fitting chapters rather than assuming
    # every chapter starts on a recto page in its own local coordinate system.
    matter = _matter_pdf(folder, book, {})
    with pikepdf.Pdf.open(matter) as pdf:
        preliminary_matter_count = len(pdf.pages)
    chapter_pdfs = []
    physical_pages = preliminary_matter_count
    for number, chapter in enumerate(selected, 1):
        if book.insert_blank_pages and physical_pages % 2 == 1:
            physical_pages += 1
        say(f"Preparing chapter {number} of {len(selected)}: {chapter.title}")
        chapter_pdf, page_count = _chapter_pdf(folder, chapter, book, physical_pages + 1)
        chapter_pdfs.append((chapter, chapter_pdf, page_count))
        physical_pages += page_count

    chapter_pages: dict[str, str] = {}
    for _ in range(8):
        matter = _matter_pdf(folder, book, chapter_pages)
        with pikepdf.Pdf.open(matter) as pdf:
            matter_count = len(pdf.pages)
        updated = _chapter_page_labels(matter_count, chapter_pdfs, book.insert_blank_pages)
        if updated == chapter_pages:
            break
        chapter_pages = updated
    else:
        matter = _matter_pdf(folder, book, chapter_pages)
    # A contents table can theoretically reflow when page labels appear. If
    # that changes front-matter parity, refit PDF chapters once against the
    # final physical positions so mirrored margins remain correct.
    with pikepdf.Pdf.open(matter) as pdf:
        final_matter_count = len(pdf.pages)
    if final_matter_count % 2 != preliminary_matter_count % 2:
        physical_pages = final_matter_count
        refitted = []
        for chapter, _path, _count in chapter_pdfs:
            if book.insert_blank_pages and physical_pages % 2 == 1:
                physical_pages += 1
            chapter_pdf, page_count = _chapter_pdf(folder, chapter, book, physical_pages + 1)
            refitted.append((chapter, chapter_pdf, page_count))
            physical_pages += page_count
        chapter_pdfs = refitted
    if book.logo_image:
        add_logo(matter, folder.path / "assets" / book.logo_image, folder.work / "book_title_logo.pdf",
                 points_mm(width_mm), points_mm(height_mm), book.logo_position)
        (folder.work / "book_title_logo.pdf").replace(matter)
    parts = [matter]
    with pikepdf.Pdf.open(matter) as pdf:
        pages_so_far = len(pdf.pages)
    headers = [""] * pages_so_far
    numbers = [""] * pages_so_far
    if book.show_page_numbers:
        numbers = ["" if index == 0 else to_roman(index + 1) for index in range(pages_so_far)]
    blank_path = folder.work / "book_blank_page.pdf"
    if book.insert_blank_pages:
        blank = pikepdf.Pdf.new()
        blank.add_blank_page(page_size=(points_mm(width_mm), points_mm(height_mm)))
        blank.save(blank_path)
    body_page_number = 0
    has_chapter_started = False
    for chapter, chapter_path, chapter_count in chapter_pdfs:
        if book.insert_blank_pages and pages_so_far % 2 == 1:
            parts.append(blank_path)
            pages_so_far += 1
            headers.append("")
            numbers.append("")
        parts.append(chapter_path)
        for page_index in range(chapter_count):
            body_page_number += 1
            physical_page = pages_so_far + page_index + 1
            headers.append(chapter.title if physical_page % 2 == 1 else book.title)
            numbers.append(str(body_page_number) if book.show_page_numbers else "")
        pages_so_far += chapter_count
        has_chapter_started = True
    safe_title = re.sub(r"[^\w.-]+", "_", book.title).strip("_") or "book"
    target = folder.output / f"{safe_title}.pdf"
    target.parent.mkdir(parents=True, exist_ok=True)
    say("Combining pages into the book PDF")
    concatenate(parts, target)
    _stamp_book_pdf(target, book, headers, numbers)
    update_metadata_file(target, book.title, ", ".join(c.name for c in book.contributors if c.name),
                         book.subject, ", ".join([book.language, book.subject, "ISBN " + book.isbn_print]))
    return target
