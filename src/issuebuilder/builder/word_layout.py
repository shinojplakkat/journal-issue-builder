"""Laying out Word articles in the journal's page format (blueprint M6, M8).

Instead of rebuilding the text from scratch, a copy of the author's own Word
file is changed: page size, mirrored margins, journal fonts and sizes for
each labelled part. LibreOffice then makes the PDF. This keeps tables,
footnotes, images and Indian scripts that a rebuild would lose.

Two modes:
  journal   restyle every labelled paragraph in the journal template
  original  keep the author's styles; only page size and margins change
"""

from __future__ import annotations

import re
from copy import copy, deepcopy
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from ..settings.defaults import PAPER_SIZES_MM
from ..settings.models import Article, LayoutSettings, MODE_JOURNAL
from ..settings.script_fonts import script_font, scripts_in

BLACK = RGBColor(0, 0, 0)
FRONT_LABELS = ("title", "subtitle", "author", "orcid", "email", "institution", "abstract", "keywords")


# --------------------------------------------------------------------------- page setup

def setup_pages(document, layout: LayoutSettings) -> None:
    """A5/A4 pages with mirrored margins and no headers or footers.

    Headers and page numbers are added later on the finished issue, so the
    numbering runs continuously across all articles.
    """
    width, height = PAPER_SIZES_MM[layout.page_size]
    for section in document.sections:
        landscape = section.page_width is not None and section.page_height is not None \
            and section.page_width > section.page_height
        section.page_width, section.page_height = (Mm(height), Mm(width)) if landscape else (Mm(width), Mm(height))
        section.top_margin = Mm(layout.margin_top)
        section.bottom_margin = Mm(layout.margin_bottom)
        section.left_margin = Mm(layout.margin_inside)
        section.right_margin = Mm(layout.margin_outside)
        section.gutter = Mm(0)
        section.header_distance = Mm(8)
        section.footer_distance = Mm(8)
        sect = section._sectPr
        for tag in ("w:headerReference", "w:footerReference", "w:titlePg", "w:pgNumType", "w:cols"):
            for el in sect.findall(qn(tag)):
                sect.remove(el)
    _set_mirror_margins(document)


def _set_mirror_margins(document) -> None:
    settings = document.settings.element
    if settings.find(qn("w:mirrorMargins")) is None:
        settings.insert(0, OxmlElement("w:mirrorMargins"))
    # Odd/even headers are not used any more.
    for el in settings.findall(qn("w:evenAndOddHeaders")):
        settings.remove(el)


def text_width_mm(layout: LayoutSettings) -> float:
    width, _ = PAPER_SIZES_MM[layout.page_size]
    return width - layout.margin_inside - layout.margin_outside


def fit_content_to_page(document, page_width_mm: float, page_height_mm: float,
                        margin_top_mm: float, margin_bottom_mm: float,
                        margin_inside_mm: float, margin_outside_mm: float,
                        source_scale: float = 1.0,
                        source_width_scale: float | None = None,
                        source_height_scale: float | None = None) -> None:
    """Fit inline and floating Word objects, plus tables, to the text area."""
    max_width_mm = page_width_mm - margin_inside_mm - margin_outside_mm
    max_height_mm = page_height_mm - margin_top_mm - margin_bottom_mm
    if max_width_mm <= 0 or max_height_mm <= 0:
        raise ValueError("Page margins leave no printable area for images and tables.")
    max_width = Mm(max_width_mm)
    max_height = Mm(max_height_mm)
    for shape in document.inline_shapes:
        try:
            if shape.width and shape.height:
                ratio = min(source_scale, max_width / shape.width, max_height / shape.height)
            else:
                ratio = 1.0
            if ratio < 1.0:
                shape.height = int(shape.height * ratio)
                shape.width = int(shape.width * ratio)
        except (AttributeError, ZeroDivisionError, TypeError):
            continue

    # Anchored pictures and text boxes are not exposed as `inline_shapes`.
    # Their A4 coordinates can otherwise leave them partially outside A5.
    page_width_emu = int(Mm(page_width_mm))
    page_height_emu = int(Mm(page_height_mm))
    min_x = int(Mm(margin_inside_mm))
    max_x = page_width_emu - int(Mm(margin_outside_mm))
    # Word's page-relative vertical origin is the top edge.
    min_y = int(Mm(margin_top_mm))
    max_y = page_height_emu - int(Mm(margin_bottom_mm))
    for anchor in document.element.body.iter(qn("wp:anchor")):
        extent = anchor.find(qn("wp:extent"))
        if extent is None:
            continue
        try:
            cx, cy = int(extent.get("cx", "0")), int(extent.get("cy", "0"))
            if cx <= 0 or cy <= 0:
                continue
            max_w_emu, max_h_emu = int(max_width), int(max_height)
            framed_tag = "{http://schemas.microsoft.com/office/word/2010/wordprocessingShape}wsp"
            is_text_frame = any(True for _ in anchor.iter(framed_tag))
            width_ratio = min(source_scale, max_w_emu / cx)
            # The rounded border is a backdrop for following body paragraphs,
            # which reflow at the book's readable body size. Fit its width to
            # the printable area and keep most of its authored height so those
            # lines remain enclosed instead of escaping the bottom border.
            frame_height_scale = max(source_scale, 0.86) if is_text_frame else source_scale
            height_ratio = min(frame_height_scale, max_h_emu / cy)
            if width_ratio < 1.0 or height_ratio < 1.0:
                cx, cy = max(1, int(cx * width_ratio)), max(1, int(cy * height_ratio))
                extent.set("cx", str(cx)); extent.set("cy", str(cy))
                for drawing_extent in anchor.iter(qn("a:ext")):
                    drawing_extent.set("cx", str(cx)); drawing_extent.set("cy", str(cy))
            pos_h = anchor.find(qn("wp:positionH"))
            if pos_h is not None:
                offset = pos_h.find(qn("wp:posOffset"))
                if offset is not None:
                    offset_scale = source_scale
                    if pos_h.get("relativeFrom") in ("column", "margin") and source_width_scale is not None:
                        offset_scale = source_width_scale
                    x = int(int(offset.text or 0) * offset_scale)
                    if pos_h.get("relativeFrom") == "page":
                        lower, upper = min_x, max(min_x, max_x - cx)
                        x = min(max(x, lower), upper)
                    else:
                        # Word uses small negative column/margin offsets to
                        # place frames just beyond the text area. Keep those
                        # offsets when the page is scaled; clamping them to
                        # zero shifts rounded callout borders over their text.
                        pass
                    offset.text = str(x)
            pos_v = anchor.find(qn("wp:positionV"))
            if pos_v is not None:
                offset = pos_v.find(qn("wp:posOffset"))
                if offset is not None:
                    offset_scale = source_scale
                    if pos_v.get("relativeFrom") in ("paragraph", "margin") and source_height_scale is not None:
                        offset_scale = source_height_scale
                    y = int(int(offset.text or 0) * offset_scale)
                    if pos_v.get("relativeFrom") == "page":
                        lower, upper = min_y, max(min_y, max_y - cy)
                        y = min(max(y, lower), upper)
                    offset.text = str(y)
        except (TypeError, ValueError):
            continue

    for table in document.element.body.iter(qn("w:tbl")):
        tbl_pr = table.find(qn("w:tblPr"))
        if tbl_pr is None:
            tbl_pr = OxmlElement("w:tblPr")
            table.insert(0, tbl_pr)
        width = tbl_pr.find(qn("w:tblW"))
        if width is None:
            width = OxmlElement("w:tblW")
            tbl_pr.append(width)
        width.set(qn("w:type"), "pct")
        width.set(qn("w:w"), "5000")  # 100 percent
        for el in tbl_pr.findall(qn("w:tblLayout")):
            tbl_pr.remove(el)
        # Fixed column widths from an A4 page would overflow an A5 page.
        grid = table.find(qn("w:tblGrid"))
        if grid is not None:
            for col in grid.findall(qn("w:gridCol")):
                col.getparent().remove(col)
        for cell in table.iter(qn("w:tcW")):
            cell.set(qn("w:type"), "auto")
            cell.set(qn("w:w"), "0")


def fit_images_and_tables(document, layout: LayoutSettings, source_scale: float = 1.0) -> None:
    """Journal-layout wrapper for the shared Word content fitting pass."""
    width, height = PAPER_SIZES_MM[layout.page_size]
    fit_content_to_page(document, width, height, layout.margin_top, layout.margin_bottom,
                        layout.margin_inside, layout.margin_outside, source_scale)


def preserve_structured_alignment(paragraph) -> bool:
    """Keep short headings, verse, options and manually arranged lines intact."""
    text = (paragraph.text or "").strip()
    if not text:
        return True
    try:
        style = paragraph.style.name.casefold()
    except (AttributeError, KeyError):
        style = ""
    if any(word in style for word in ("poem", "verse", "list", "heading", "title", "subtitle")):
        return True
    if "\t" in text or paragraph._p.xpath(".//w:br | .//w:cr"):
        return True
    ppr = paragraph._p.pPr
    if ppr is not None and ppr.find(qn("w:numPr")) is not None:
        return True
    return len(text) <= 80


def _has_framed_shape(paragraph) -> bool:
    """Whether paragraph text is laid over a floating DrawingML text frame."""
    tag = "{http://schemas.microsoft.com/office/word/2010/wordprocessingShape}wsp"
    return any(True for _ in paragraph._p.iter(tag))


def _framed_text_paragraphs(document) -> set:
    """Find paragraphs following a floating border shape and inside its frame."""
    paragraphs = list(document.element.body.iter(qn("w:p")))
    framed = set()
    for index, element in enumerate(paragraphs):
        if not _has_framed_shape(Paragraph(element, document._body)):
            continue
        for following in paragraphs[index + 1:]:
            paragraph = Paragraph(following, document._body)
            if not paragraph.text.strip():
                break
            framed.add(following)
    return framed


def _scale_framed_paragraph(paragraph, scale: float) -> None:
    """Scale a framed callout's typography and spacing with its resized shape."""
    if scale >= 1:
        return
    fmt = paragraph.paragraph_format
    for name in ("left_indent", "right_indent", "first_line_indent", "space_before", "space_after"):
        value = getattr(fmt, name)
        if value is not None:
            setattr(fmt, name, Pt(value.pt * scale))
    line_spacing = fmt.line_spacing
    if line_spacing is not None and not isinstance(line_spacing, (int, float)):
        fmt.line_spacing = Pt(line_spacing.pt * scale)
    elif line_spacing is None:
        # Do not let the newly applied book Normal style impose its full-size
        # fixed leading on text that has been scaled down with the frame.
        fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
    for run in paragraph.runs:
        if run.font.size is not None:
            run.font.size = Pt(run.font.size.pt * scale)


# --------------------------------------------------------------------------- fonts

def set_run_font(run, name: str | None, size_pt: float | None, indic_font: str | None = None,
                 complex_font: str | None = None) -> None:
    """Set Latin and complex-script font and size for one run."""
    if complex_font is None:
        scripts = scripts_in(run.text or "")
        if scripts:
            complex_font = script_font(sorted(scripts)[0], indic_font or "")
    if size_pt:
        run.font.size = Pt(size_pt)
    rpr = run._element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is None:
        fonts = OxmlElement("w:rFonts")
        rpr.insert(0, fonts)
    if name:
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
            fonts.set(qn(attr), name)
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme"):
            fonts.attrib.pop(qn(attr), None)
    if complex_font or indic_font:
        fonts.set(qn("w:cs"), complex_font or indic_font)
        fonts.attrib.pop(qn("w:cstheme"), None)
    if size_pt:
        size_cs = rpr.find(qn("w:szCs"))
        if size_cs is None:
            size_cs = OxmlElement("w:szCs")
            rpr.append(size_cs)
        size_cs.set(qn("w:val"), str(int(round(size_pt * 2))))


def set_style_font(style, name: str, size_pt: float, indic_font: str) -> None:
    style.font.name = name
    style.font.size = Pt(size_pt)
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is not None:
        for attr in ("w:ascii", "w:hAnsi", "w:eastAsia"):
            fonts.set(qn(attr), name)
        fonts.set(qn("w:cs"), indic_font)
        for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            fonts.attrib.pop(qn(attr), None)
    size_cs = rpr.find(qn("w:szCs"))
    if size_cs is None:
        size_cs = OxmlElement("w:szCs")
        rpr.append(size_cs)
    size_cs.set(qn("w:val"), str(int(round(size_pt * 2))))


def _remove_page_breaks(paragraph) -> None:
    for br in paragraph._p.iter(qn("w:br")):
        if br.get(qn("w:type")) == "page":
            br.getparent().remove(br)
    ppr = paragraph._p.pPr
    if ppr is not None:
        for el in ppr.findall(qn("w:pageBreakBefore")):
            ppr.remove(el)


def _has_content_other_than_text(paragraph) -> bool:
    p = paragraph._p
    return any(True for _ in p.iter(qn("w:drawing"))) or any(True for _ in p.iter(qn("w:pict"))) \
        or any(True for _ in p.iter("{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath"))


def _split_run_by_script(run: Run) -> list[Run]:
    """Split mixed-script text so bilingual runs can receive separate typography."""
    text = run.text
    if not text:
        return [run]
    segments: list[tuple[str, str]] = []
    active = ""
    for character in text:
        found = next(iter(scripts_in(character)), "")
        script = found or active
        if segments and segments[-1][0] == script:
            segments[-1] = (script, segments[-1][1] + character)
        else:
            segments.append((script, character))
        if found:
            active = found
    if len(segments) < 2:
        return [run]
    element = run._element
    parent = element.getparent()
    index = parent.index(element)
    output = []
    for offset, (_script, value) in enumerate(segments):
        clone = deepcopy(element)
        parent.insert(index + offset, clone)
        part = Run(clone, run._parent)
        part.text = value
        output.append(part)
    parent.remove(element)
    return output


# --------------------------------------------------------------------------- restyling

def _rgb(value: str) -> RGBColor:
    value = (value or "").strip().lstrip("#")
    try:
        return RGBColor.from_string(value.upper()) if len(value) == 6 else BLACK
    except ValueError:
        return BLACK


def _abstract_style(paragraph, style: str, label: str) -> None:
    """Shaded box or thin rules around the abstract and keywords."""
    ppr = paragraph._p.get_or_add_pPr()
    if style == "shaded":
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "EEF2F6")
        ppr.append(shd)
    elif style == "ruled":
        borders = OxmlElement("w:pBdr")
        for side in ("top", "bottom") if label == "abstract" else ("bottom",):
            edge = OxmlElement(f"w:{side}")
            edge.set(qn("w:val"), "single")
            edge.set(qn("w:sz"), "4")
            edge.set(qn("w:space"), "4")
            edge.set(qn("w:color"), "8A8A8A")
            borders.append(edge)
        ppr.append(borders)


def apply_columns(document, layout: LayoutSettings, split_after=None) -> None:
    """Two columns of body text, with the title block above them at full width.

    In Word files a section's settings live in its last paragraph, so a
    one-column section is closed after the title block (split_after) and the
    rest of the article continues on the same page in two columns.
    """
    if int(getattr(layout, "columns", 1) or 1) < 2:
        return
    body = document.element.body
    final = body.find(qn("w:sectPr"))
    if final is None:
        return
    gap_twips = str(int(round(layout.column_gap_mm / 25.4 * 1440)))
    if split_after is not None and split_after.getparent() is body:
        front = deepcopy(final)
        for el in front.findall(qn("w:cols")) + front.findall(qn("w:type")):
            front.remove(el)
        one = OxmlElement("w:cols")
        one.set(qn("w:num"), "1")
        _insert_after_margins(front, one)
        split_after.get_or_add_pPr().append(front)
        kind = OxmlElement("w:type")
        kind.set(qn("w:val"), "continuous")
        page_size = final.find(qn("w:pgSz"))
        if page_size is not None:
            page_size.addprevious(kind)
        else:
            final.insert(0, kind)
    for el in final.findall(qn("w:cols")):
        final.remove(el)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(int(layout.columns)))
    cols.set(qn("w:space"), gap_twips)
    _insert_after_margins(final, cols)
    # Pictures wider than a column are scaled to the column width.
    width_mm, _ = PAPER_SIZES_MM[layout.page_size]
    column_mm = (width_mm - layout.margin_inside - layout.margin_outside
                 - layout.column_gap_mm * (layout.columns - 1)) / layout.columns
    limit = Mm(column_mm)
    for shape in document.inline_shapes:
        try:
            if shape.width and shape.width > limit:
                ratio = limit / shape.width
                shape.height = int(shape.height * ratio)
                shape.width = limit
        except (AttributeError, TypeError, ZeroDivisionError):
            continue


def _insert_after_margins(sect, element) -> None:
    margins = sect.find(qn("w:pgMar"))
    if margins is not None:
        margins.addnext(element)
    else:
        sect.append(element)


def restyle(document, article: Article, layout: LayoutSettings) -> None:
    """Apply the journal template to the labelled paragraphs (journal mode)."""
    body, heading, indic = layout.body_font, layout.heading_font, layout.indic_font
    normal = document.styles["Normal"]
    set_style_font(normal, body, layout.body_pt, indic)
    for name, size in (("Footnote Text", layout.footnote_pt), ("Endnote Text", layout.footnote_pt)):
        try:
            set_style_font(document.styles[name], body, size, indic)
        except KeyError:
            pass

    labels = {b.i: b.label for b in article.blocks}
    paragraphs = document.paragraphs
    alignments = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                  "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
    title_align = WD_ALIGN_PARAGRAPH.LEFT if layout.title_alignment == "left" else WD_ALIGN_PARAGRAPH.CENTER
    heading_rgb = _rgb(layout.heading_color)

    # Remove ignored paragraphs and empty spacing paragraphs, from the end so
    # the indexes of the earlier ones stay valid.
    for index in range(len(paragraphs) - 1, -1, -1):
        p = paragraphs[index]
        if labels.get(index) == "ignore" or (not p.text.strip() and not _has_content_other_than_text(p)):
            p._p.getparent().remove(p._p)
            labels.pop(index, None)

    kept = [(i, p) for i, p in enumerate(paragraphs) if p._p.getparent() is not None]
    last_front = None
    for index, p in kept:
        label = labels.get(index, "body")
        original_alignment = p.alignment
        structured = preserve_structured_alignment(p)
        _remove_page_breaks(p)
        fmt = p.paragraph_format
        if not structured:
            fmt.first_line_indent = None
            fmt.left_indent = None
            fmt.right_indent = None
            fmt.space_before = Pt(0)
            fmt.space_after = Pt(0)
            fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
        size, font, bold, italic = layout.body_pt, body, None, None
        align = alignments.get(layout.paragraph_alignment, WD_ALIGN_PARAGRAPH.JUSTIFY)
        if not structured:
            fmt.space_after = Pt(layout.paragraph_space_after_pt)

        if label == "title":
            size, font, bold, align = layout.title_pt, heading, True, title_align
            fmt.space_after = Pt(4)
            fmt.keep_with_next = True
        elif label == "subtitle":
            size, italic, align = layout.subtitle_pt, True, title_align
            fmt.space_after = Pt(4)
        elif label == "author":
            size, align = layout.body_pt, title_align
            fmt.space_before = Pt(6)
        elif label in ("orcid", "email", "institution"):
            size, align = layout.abstract_pt, title_align
            italic = label == "institution"
        elif label in ("abstract", "keywords"):
            size = layout.abstract_pt
            fmt.left_indent = Mm(5)
            fmt.right_indent = Mm(5)
            first_abstract = label == "abstract" and (last_front is None or labels.get(last_front) != "abstract")
            fmt.space_before = Pt(10 if first_abstract or label == "keywords" else 0)
            if label == "abstract" and p.text.strip().lower() in ("abstract", "summary"):
                bold, align = True, title_align
            _abstract_style(p, layout.abstract_style, label)
        elif label == "heading1":
            size, font, bold, align = layout.h1_pt, heading, True, WD_ALIGN_PARAGRAPH.LEFT
            fmt.space_before, fmt.space_after, fmt.keep_with_next = Pt(12), Pt(4), True
        elif label == "heading2":
            size, font, bold, italic, align = layout.h2_pt, heading, True, True, WD_ALIGN_PARAGRAPH.LEFT
            fmt.space_before, fmt.space_after, fmt.keep_with_next = Pt(8), Pt(3), True
        elif label == "references":
            size = layout.ref_pt
            fmt.left_indent = Mm(5)
            fmt.first_line_indent = Mm(-5)  # hanging indent
            fmt.space_after = Pt(2)
            align = WD_ALIGN_PARAGRAPH.LEFT
        elif label == "other":
            size = layout.abstract_pt
        else:  # body
            if not structured:
                fmt.first_line_indent = Mm(5)

        if label in ("body", "other") and structured:
            align = original_alignment if original_alignment in (
                WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.RIGHT
            ) else WD_ALIGN_PARAGRAPH.LEFT

        if _has_content_other_than_text(p):
            # Pictures and equations: exact line spacing would cut them off.
            fmt.first_line_indent = None
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            continue
        if label in ("body", "other") and not structured:
            # Body lines on a fixed grid (11 on 14 pt by default, section 7.1).
            fmt.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            fmt.line_spacing = Pt(layout.line_pt * (size / layout.body_pt))
        p.alignment = align
        for original_run in list(p.runs):
            for run in _split_run_by_script(original_run):
                scripts = scripts_in(run.text or "")
                script = sorted(scripts)[0] if scripts else ""
                complex_font = script_font(script, indic, layout.script_fonts,
                                           headings=font == heading) if scripts else None
                run_size = size
                if script and layout.script_sizes.get(script):
                    # Preserve the paragraph hierarchy while applying the configured
                    # language size as its body-text baseline.
                    run_size *= layout.script_sizes[script] / max(layout.body_pt, 0.1)
                # Superscript markers and footnote numbers keep their own size.
                if run.font.superscript or run._element.find(qn("w:footnoteReference")) is not None:
                    set_run_font(run, font, None, indic, complex_font)
                    continue
                set_run_font(run, font, run_size, indic, complex_font)
                if bold is not None:
                    run.font.bold = bold
                if italic is not None:
                    run.font.italic = italic
                if label in ("title", "subtitle", "heading1", "heading2"):
                    # The layout's heading colour (Word heading styles are often blue).
                    run.font.color.rgb = heading_rgb
        if label in FRONT_LABELS:
            last_front = index

    front = {}
    for index, p in kept:
        label = labels.get(index, "body")
        if label in FRONT_LABELS and p._p.getparent() is not None:
            front.setdefault(label, []).append(p._p)
    split_after = first_page(document, article, layout, front, last_front, paragraphs)
    apply_columns(document, layout, split_after)


# --------------------------------------------------------------------------- article first page

FIRST_PAGE_DESIGNS = {
    "classic": "Classic: centred title, authors and abstract",
    "modern": "Modern: everything at the left, a coloured rule under the title",
    "boxed": "Boxed: the abstract and keywords in a shaded box",
    "ruled": "Ruled: centred, with rules above and below the abstract",
    "compact": "Compact: small and dense, authors on one line",
}
AUTHOR_PLACEMENTS = {"below_title": "Below the title", "left_column": "In a column at the left of the abstract"}


def _border(p_element, sides=("bottom",), colour="8A8A8A", size=4, space=4) -> None:
    ppr = p_element.get_or_add_pPr()
    for old in ppr.findall(qn("w:pBdr")):
        ppr.remove(old)
    borders = OxmlElement("w:pBdr")
    for side in sides:
        edge = OxmlElement(f"w:{side}")
        edge.set(qn("w:val"), "single")
        edge.set(qn("w:sz"), str(size))
        edge.set(qn("w:space"), str(space))
        edge.set(qn("w:color"), colour)
        borders.append(edge)
    ppr.append(borders)


def _shade(p_element, fill="EEF2F6") -> None:
    ppr = p_element.get_or_add_pPr()
    for old in ppr.findall(qn("w:shd")):
        ppr.remove(old)
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), fill)
    ppr.append(shd)


def _new_paragraph(after, parent, pieces, layout: LayoutSettings, size: float, align, *, bold=False,
                   before_pt: float = 0, after_pt: float = 0):
    """A new paragraph after the element `after`; pieces are (text, italic)."""
    element = OxmlElement("w:p")
    after.addnext(element)
    para = Paragraph(element, parent)
    for text, italic in pieces:
        run = para.add_run(text)
        scripts = scripts_in(text)
        complex_font = script_font(sorted(scripts)[0], layout.indic_font, layout.script_fonts) if scripts else None
        set_run_font(run, layout.body_font, size, layout.indic_font, complex_font)
        run.font.italic = italic or None
        if bold:
            run.font.bold = True
    para.alignment = align
    para.paragraph_format.space_before = Pt(before_pt)
    para.paragraph_format.space_after = Pt(after_pt)
    return element


def _align(elements, align) -> None:
    for element in elements:
        ppr = element.get_or_add_pPr()
        for old in ppr.findall(qn("w:jc")):
            ppr.remove(old)
        jc = OxmlElement("w:jc")
        jc.set(qn("w:val"), {WD_ALIGN_PARAGRAPH.LEFT: "left", WD_ALIGN_PARAGRAPH.CENTER: "center",
                             WD_ALIGN_PARAGRAPH.JUSTIFY: "both"}.get(align, "left"))
        ppr.append(jc)


def _indent(elements, left_mm: float = 0, right_mm: float = 0) -> None:
    for element in elements:
        ppr = element.get_or_add_pPr()
        for old in ppr.findall(qn("w:ind")):
            ppr.remove(old)
        ind = OxmlElement("w:ind")
        ind.set(qn("w:left"), str(int(left_mm * 56.7)))
        ind.set(qn("w:right"), str(int(right_mm * 56.7)))
        ppr.append(ind)


def _font_size(elements, size: float) -> None:
    for element in elements:
        for rpr in element.iter(qn("w:rPr")):
            for tag in ("w:sz", "w:szCs"):
                for old in rpr.findall(qn(tag)):
                    rpr.remove(old)
                el = OxmlElement(tag)
                el.set(qn("w:val"), str(int(round(size * 2))))
                rpr.append(el)


def first_page(document, article: Article, layout: LayoutSettings, front: dict, last_front, paragraphs):
    """Arrange the title block of the article's first page.

    Hides the details switched off, adds the dates, DOI and "How to cite"
    lines, applies the chosen design and, if asked, moves the authors into a
    column at the left of the abstract. Returns the element after which the
    full-width part ends (for two-column articles).
    """

    design = layout.first_page_design if layout.first_page_design in FIRST_PAGE_DESIGNS else "classic"
    hide = {"institution": not layout.show_affiliations, "orcid": not layout.show_orcid,
            "email": not layout.show_email, "abstract": not layout.show_abstract,
            "keywords": not layout.show_keywords}
    for label, hidden in hide.items():
        if hidden:
            for element in front.pop(label, []):
                if element.getparent() is not None:
                    element.getparent().remove(element)
    order = [el for label in FRONT_LABELS for el in front.get(label, [])]
    if not order:
        return None
    parent = paragraphs[0]._parent
    body = document.element.body
    # Elements in document order.
    position = {el: i for i, el in enumerate(body.iterchildren())}
    order = sorted((el for el in order if el in position), key=position.get)
    if not order:
        return None
    last = order[-1]
    centre = WD_ALIGN_PARAGRAPH.CENTER
    left = WD_ALIGN_PARAGRAPH.LEFT
    block_align = left if design in ("modern", "compact") or layout.title_alignment == "left" else centre

    # Dates and DOI (blueprint M6), then "How to cite".
    info = []
    words = getattr(article, "page_labels", None) or {}
    dates = ([f"{words.get(k, k.capitalize())}: {v}" for k, v in article.dates.items() if v]
             if layout.show_dates else [])
    anchor = last
    lines = []
    if dates:
        lines.append("   ".join(dates))
    if article.doi and layout.show_doi:
        lines.append(f"DOI: https://doi.org/{article.doi}")
    info_anchor = last
    for text in lines:
        info_anchor = _new_paragraph(info_anchor, parent, [(text, False)], layout, layout.ref_pt, block_align,
                                     before_pt=4)
        info.append(info_anchor)
    if info:
        anchor = info[-1]

    cite = []
    pieces = getattr(article, "cite_pieces", None) or {}
    styles = []
    if layout.cite_mla and pieces.get("mla"):
        styles.append(("MLA", pieces["mla"]))
    if layout.cite_apa and pieces.get("apa"):
        styles.append(("APA", pieces["apa"]))
    if styles:
        cite_anchor = anchor
        cite_anchor = _new_paragraph(cite_anchor, parent, [(words.get("how_to_cite", "How to cite this article"), False)], layout,
                                     layout.ref_pt, WD_ALIGN_PARAGRAPH.LEFT, bold=True, before_pt=8)
        cite.append(cite_anchor)
        for name, style_pieces in styles:
            label = [(f"{name}: ", False)] if len(styles) > 1 else []
            cite_anchor = _new_paragraph(cite_anchor, parent, label + style_pieces, layout, layout.ref_pt,
                                         WD_ALIGN_PARAGRAPH.LEFT, before_pt=1)
            cite.append(cite_anchor)
        anchor = cite_anchor

    title_part = front.get("title", []) + front.get("subtitle", [])
    authors = front.get("author", [])
    details = front.get("institution", []) + front.get("orcid", []) + front.get("email", [])
    summary = front.get("abstract", []) + front.get("keywords", [])
    accent = (layout.heading_color or "#17324D").lstrip("#").upper()

    # ---------------------------------------------------------------- designs
    if design == "modern":
        _align(title_part + authors + details + info, left)
        if title_part:
            _border(title_part[-1], ("bottom",), accent, 12, 6)
        _indent(summary)
    elif design == "boxed":
        for el in summary:
            _shade(el)
        if summary:
            _border(summary[0], ("top", "left", "right") if len(summary) > 1 else ("top", "left", "right", "bottom"),
                    "B8C4D0", 4, 4)
            for el in summary[1:-1]:
                _border(el, ("left", "right"), "B8C4D0", 4, 4)
            if len(summary) > 1:
                _border(summary[-1], ("left", "right", "bottom"), "B8C4D0", 4, 4)
        _indent(summary, 2, 2)
    elif design == "ruled":
        if summary:
            _border(summary[0], ("top",), "6B6B6B", 6, 6)
            _border(summary[-1], ("bottom",), "6B6B6B", 6, 6)
            for el in summary[1:-1]:
                ppr = el.get_or_add_pPr()
                for old in ppr.findall(qn("w:pBdr")):
                    ppr.remove(old)
        _indent(summary, 8, 8)
    elif design == "compact":
        _align(title_part + authors + details + info, left)
        _font_size(details, max(7.0, layout.abstract_pt - 1))
        _font_size(summary, max(7.0, layout.abstract_pt - 0.5))
        _indent(summary)
        if authors and len(authors) > 1:
            # Several author lines become one line: "A, B and C".
            names = [Paragraph(el, parent).text.strip() for el in authors]
            joined = ", ".join(names[:-1]) + " and " + names[-1]
            first = Paragraph(authors[0], parent)
            for run in first.runs[1:]:
                run._r.getparent().remove(run._r)
            if first.runs:
                first.runs[0].text = joined
            for el in authors[1:]:
                if el.getparent() is not None:
                    el.getparent().remove(el)
            authors = authors[:1]
        if summary:
            _border(summary[-1], ("bottom",), "8A8A8A", 4, 6)
    # classic: as laid out by restyle.

    if cite:
        _font_size(cite, max(7.0, layout.ref_pt - 0.5))

    # ---------------------------------------------------------------- authors at the left
    end = anchor
    if layout.authors_placement == "left_column" and (authors or details) and (summary or cite):
        side = [el for el in authors + details + info if el.getparent() is not None]
        main = [el for el in summary + cite if el.getparent() is not None]
        side.sort(key=lambda el: position.get(el, 10 ** 6))
        first_moved = min(side + main, key=lambda el: position.get(el, 10 ** 6))
        table = document.add_table(rows=1, cols=2)._tbl
        first_moved.addprevious(table)
        _plain_table(table, layout, 0.34)
        cells = table.findall(qn("w:tr"))[0].findall(qn("w:tc"))
        for cell, elements in zip(cells, (side, main)):
            for old in cell.findall(qn("w:p")):
                cell.remove(old)
            for el in elements:
                cell.append(el)
        _align(side + main, left)
        _indent(main)
        for el in side:
            ppr = el.get_or_add_pPr()
            for old in ppr.findall(qn("w:pBdr")) + ppr.findall(qn("w:spacing")):
                ppr.remove(old)
            spacing = OxmlElement("w:spacing")
            spacing.set(qn("w:before"), "0")
            spacing.set(qn("w:after"), "60")
            ppr.append(spacing)
        _font_size([el for el in side if el not in authors], max(7.0, layout.abstract_pt - 1))
        spacer = OxmlElement("w:p")
        table.addnext(spacer)
        end = spacer
    return end


def _plain_table(table, layout: LayoutSettings, left_share: float) -> None:
    """A borderless two-column table across the text width."""
    width_mm = text_width_mm(layout)
    tbl_pr = table.find(qn("w:tblPr"))
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        table.insert(0, tbl_pr)
    for tag in ("w:tblStyle", "w:tblBorders", "w:tblW", "w:tblLayout"):
        for old in tbl_pr.findall(qn(tag)):
            tbl_pr.remove(old)
    width = OxmlElement("w:tblW")
    width.set(qn("w:w"), str(int(width_mm * 56.7)))
    width.set(qn("w:type"), "dxa")
    tbl_pr.append(width)
    fixed = OxmlElement("w:tblLayout")
    fixed.set(qn("w:type"), "fixed")
    tbl_pr.append(fixed)
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        edge = OxmlElement(f"w:{side}")
        edge.set(qn("w:val"), "nil")
        borders.append(edge)
    tbl_pr.append(borders)
    left_w = int(width_mm * left_share * 56.7)
    right_w = int(width_mm * 56.7) - left_w
    grid = table.find(qn("w:tblGrid"))
    if grid is not None:
        for col, w in zip(grid.findall(qn("w:gridCol")), (left_w, right_w)):
            col.set(qn("w:w"), str(w))
    for cell, w in zip(table.iter(qn("w:tc")), (left_w, right_w)):
        tc_pr = cell.find(qn("w:tcPr"))
        if tc_pr is None:
            tc_pr = OxmlElement("w:tcPr")
            cell.insert(0, tc_pr)
        for old in tc_pr.findall(qn("w:tcW")):
            tc_pr.remove(old)
        tcw = OxmlElement("w:tcW")
        tcw.set(qn("w:w"), str(w))
        tcw.set(qn("w:type"), "dxa")
        tc_pr.append(tcw)


def apply_reviewed_blocks(document, article: Article) -> Article:
    """Apply editor text edits, merges and splits to a working Word copy."""
    original = list(document.paragraphs)
    targets = []
    for block in article.blocks:
        indices = block.source_indices or [block.i]
        indices = [i for i in indices if 0 <= i < len(original)]
        if not indices:
            continue
        first = original[indices[0]]
        targets.append((block, indices, first))
        if len(indices) > 1:
            first.text = block.text.replace("\n\n", "\n")
            for index in indices[1:]:
                paragraph = original[index]
                if paragraph._p.getparent() is not None:
                    paragraph._p.getparent().remove(paragraph._p)
        elif first.text != block.text:
            first.text = block.text.replace("\n\n", "\n")

    # Consecutive blocks that point to one original paragraph are a reviewed split.
    split_groups: dict[int, list] = {}
    for block, indices, paragraph in targets:
        if len(indices) == 1:
            split_groups.setdefault(indices[0], []).append((block, paragraph))
    target_paragraphs = {}
    for block, indices, paragraph in targets:
        target_paragraphs[id(block)] = paragraph
    for source_index, group in split_groups.items():
        if len(group) < 2:
            continue
        source = original[source_index]
        source.text = group[0][0].text
        previous = source
        for block, _ in group[1:]:
            node = deepcopy(source._p)
            previous._p.addnext(node)
            paragraph = Paragraph(node, source._parent)
            paragraph.text = block.text
            target_paragraphs[id(block)] = paragraph
            previous = paragraph

    current_indices = {paragraph._p: index for index, paragraph in enumerate(document.paragraphs)}
    rebuilt = copy(article)
    rebuilt.blocks = []
    for block, _indices, _paragraph in targets:
        paragraph = target_paragraphs[id(block)]
        index = current_indices.get(paragraph._p)
        if index is None:
            continue
        updated = copy(block)
        updated.i = index
        updated.source_indices = [index]
        if updated.label == "references" and updated.reference_style in ("mla9", "apa7"):
            _format_reference_italics(paragraph, updated.text.replace("\n\n", "\n"), updated.italic_terms)
        rebuilt.blocks.append(updated)
    return rebuilt


def _format_reference_italics(paragraph, text: str, italic_terms: list[str]) -> None:
    """Write a reference paragraph and italicize its MLA title/container terms."""
    paragraph.clear()
    matches = []
    for term in italic_terms:
        if not term:
            continue
        start = text.find(term)
        if start >= 0 and not any(start < end and start + len(term) > begin for begin, end, _ in matches):
            matches.append((start, start + len(term), term))
    matches.sort()
    cursor = 0
    for start, end, term in matches:
        if start > cursor:
            paragraph.add_run(text[cursor:start])
        run = paragraph.add_run(text[start:end])
        run.italic = True
        cursor = end
    if cursor < len(text):
        paragraph.add_run(text[cursor:])


def apply_reference_edits(document, article: Article) -> None:
    """Apply approved MLA text even when original article typography is retained."""
    original = list(document.paragraphs)
    for block in article.blocks:
        if block.label != "references" or block.reference_style not in ("mla9", "apa7"):
            continue
        indices = block.source_indices or [block.i]
        valid = [index for index in indices if 0 <= index < len(original)]
        if not valid:
            continue
        text = block.text.replace("\n\n", "\n")
        paragraph = original[valid[0]]
        paragraph.text = text
        _format_reference_italics(paragraph, text, block.italic_terms)


def align_body_paragraphs(document, article: Article, layout: LayoutSettings) -> None:
    """Apply issue alignment and spacing when full typography restyling is off."""
    alignments = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
                  "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
    selected = alignments.get(layout.paragraph_alignment, WD_ALIGN_PARAGRAPH.JUSTIFY)
    labels = {block.i: block.label for block in article.blocks}
    protected = set(FRONT_LABELS) | {"heading1", "heading2", "references"}
    for index, paragraph in enumerate(document.paragraphs):
        style_name = paragraph.style.name.lower()
        if labels.get(index) in protected or style_name.startswith("heading") or style_name == "title":
            if labels.get(index) == "references":
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
            continue
        if preserve_structured_alignment(paragraph):
            if paragraph.alignment not in (WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER,
                                           WD_ALIGN_PARAGRAPH.RIGHT):
                paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
        else:
            paragraph.alignment = selected
        if not preserve_structured_alignment(paragraph):
            paragraph.paragraph_format.space_after = Pt(layout.paragraph_space_after_pt)


# --------------------------------------------------------------------------- accessibility, wide tables

def image_descriptions(document) -> list[str]:
    """The description (alt text) of every picture, in document order."""
    return [(el.get("descr") or "") for el in document.element.body.iter(qn("wp:docPr"))]


def read_image_descriptions(path: Path) -> list[str]:
    try:
        return image_descriptions(Document(str(path)))
    except Exception:
        return []


def apply_alt_texts(document, alt_texts: list[str]) -> None:
    """Write the editor's descriptions into the pictures; LibreOffice carries
    them into the PDF as alternate text."""
    for el, text in zip(document.element.body.iter(qn("wp:docPr")), alt_texts):
        if text and text.strip():
            el.set("descr", text.strip())


def table_columns(table) -> int:
    rows = table.findall(qn("w:tr"))
    return max((len(row.findall(qn("w:tc"))) for row in rows), default=0)


WIDE_TABLE_COLUMNS = 6
LANDSCAPE_TABLE_COLUMNS = 7


def shrink_wide_tables(document, layout: LayoutSettings) -> int:
    """Smaller text in tables with many columns, so they fit the page width."""
    count = 0
    size = max(7.0, min(layout.body_pt - 2, layout.ref_pt))
    for table in document.element.body.iter(qn("w:tbl")):
        if table_columns(table) < WIDE_TABLE_COLUMNS:
            continue
        count += 1
        for run_pr in table.iter(qn("w:rPr")):
            for tag in ("w:sz", "w:szCs"):
                for old in run_pr.findall(qn(tag)):
                    run_pr.remove(old)
                el = OxmlElement(tag)
                el.set(qn("w:val"), str(int(size * 2)))
                run_pr.append(el)
        for run in table.iter(qn("w:r")):
            if run.find(qn("w:rPr")) is None:
                run_pr = OxmlElement("w:rPr")
                for tag in ("w:sz", "w:szCs"):
                    el = OxmlElement(tag)
                    el.set(qn("w:val"), str(int(size * 2)))
                    run_pr.append(el)
                run.insert(0, run_pr)
    return count


FULL_WIDTH_TABLE_COLUMNS = 4


def _section_break(final, columns: int, continuous: bool):
    """A paragraph that ends a section with this many columns (Word keeps section settings in the
    last paragraph of the section)."""
    sect = deepcopy(final)
    for el in sect.findall(qn("w:cols")) + sect.findall(qn("w:type")):
        sect.remove(el)
    for el in sect.findall(qn("w:headerReference")) + sect.findall(qn("w:footerReference")) \
            + sect.findall(qn("w:titlePg")) + sect.findall(qn("w:pgNumType")):
        sect.remove(el)                               # headers continue from the article's first section
    if continuous:
        _set_continuous(sect)
    cols = OxmlElement("w:cols")
    cols.set(qn("w:num"), str(columns))
    if columns > 1 and final.find(qn("w:cols")) is not None:
        cols.set(qn("w:space"), final.find(qn("w:cols")).get(qn("w:space"), "425"))
    _insert_after_margins(sect, cols)
    paragraph = OxmlElement("w:p")
    p_pr = OxmlElement("w:pPr")
    spacing = OxmlElement("w:spacing")
    for key, value in (("before", "0"), ("after", "0"), ("line", "20"), ("lineRule", "exact")):
        spacing.set(qn(f"w:{key}"), value)
    p_pr.append(spacing)
    p_pr.append(sect)
    paragraph.append(p_pr)
    return paragraph


def full_width_tables(document, layout: LayoutSettings, skip_columns: int | None = None) -> int:
    """In a two-column layout, a table with several columns (and its caption) is set across the
    whole page width, between the columns of text, instead of being squeezed into one column."""
    columns = int(getattr(layout, "columns", 1) or 1)
    body = document.element.body
    final = body.find(qn("w:sectPr"))
    if columns < 2 or final is None:
        return 0
    count = 0
    for table in list(body.iterchildren(qn("w:tbl"))):
        width = table_columns(table)
        if width < FULL_WIDTH_TABLE_COLUMNS or (skip_columns and width >= skip_columns):
            continue
        first = last = table
        before, after = _sibling(table, -1), _sibling(table, 1)
        if before is not None and before.tag == qn("w:p") and caption_label("".join(before.itertext())):
            first = before
        elif after is not None and after.tag == qn("w:p") and caption_label("".join(after.itertext())):
            last = after
        if first.getprevious() is None or any(el.tag == qn("w:sectPr") for el in first.getprevious().iter()):
            continue                                   # right after a section break: leave as it is
        first.addprevious(_section_break(final, columns, continuous=True))
        last.addnext(_section_break(final, 1, continuous=True))
        count += 1
    if count and final.find(qn("w:type")) is None:
        _set_continuous(final)
    return count


def _set_continuous(sect) -> None:
    kind = OxmlElement("w:type")
    kind.set(qn("w:val"), "continuous")
    page_size = sect.find(qn("w:pgSz"))
    if page_size is not None:
        page_size.addprevious(kind)
    else:
        sect.append(kind)


def landscape_wide_tables(document, layout: LayoutSettings) -> int:
    """Put each very wide table on its own landscape page(s).

    The page is turned when the issue is assembled, as printed journals do:
    the table reads from the bottom up, its top towards the spine side.
    """
    from copy import deepcopy

    body = document.element.body
    final = body.find(qn("w:sectPr"))
    if final is None:
        return 0
    count = 0
    for table in list(body.iterchildren(qn("w:tbl"))):
        if table_columns(table) < LANDSCAPE_TABLE_COLUMNS:
            continue
        count += 1
        portrait = deepcopy(final)
        for el in portrait.findall(qn("w:type")):
            portrait.remove(el)
        landscape = deepcopy(portrait)
        size = landscape.find(qn("w:pgSz"))
        if size is not None:
            w, h = size.get(qn("w:w")), size.get(qn("w:h"))
            size.set(qn("w:w"), h)
            size.set(qn("w:h"), w)
            size.set(qn("w:orient"), "landscape")
        margins = landscape.find(qn("w:pgMar"))
        if margins is not None:
            mm = 56.7  # twips per mm
            margins.set(qn("w:left"), str(int(layout.margin_bottom * mm)))
            margins.set(qn("w:right"), str(int((layout.margin_top + 4) * mm)))
            margins.set(qn("w:top"), str(int(layout.margin_outside * mm)))
            margins.set(qn("w:bottom"), str(int(layout.margin_inside * mm)))
        for el in landscape.findall(qn("w:cols")):
            landscape.remove(el)
        before = OxmlElement("w:p")
        before_pr = OxmlElement("w:pPr")
        before_pr.append(portrait)
        before.append(before_pr)
        after = OxmlElement("w:p")
        after_pr = OxmlElement("w:pPr")
        after_pr.append(landscape)
        after.append(after_pr)
        table.addprevious(before)
        table.addnext(after)
    return count


# --------------------------------------------------------------------------- captions and table style

TABLE_STYLES = {
    "shaded": "Shaded header row, thin lines",
    "lines": "Rules above and below, no shading",
    "grid": "Thin lines round every cell",
    "keep": "As submitted",
}
CAPTION_WORDS = (r"Figure|Fig\.?|Table|Tab\.|Chart|Graph|Plate|Diagram|Map|Illustration|Image|Photo|Exhibit"
                 r"|ചിത്രം|പട്ടിക|ചാർട്ട്|ഗ്രാഫ്|ഭൂപടം|രേഖാചിത്രം|പട്ടം"
                 r"|चित्र|सारणी|तालिका|आरेख|मानचित्र|रेखाचित्र")
CAPTION_RE = re.compile(rf"^\s*(?P<label>(?:{CAPTION_WORDS})\s*(?:No\.?\s*)?"
                        r"[0-9०-९൦-൯]+(?:[.\-–][0-9०-९൦-൯]+)*[a-z]?|(?:" + CAPTION_WORDS + r")\s+[IVXLC]+\b)"
                        r"(?P<sep>\s*[.:)\-–—|]\s*|\s+|$)", re.IGNORECASE)


def caption_label(text: str) -> str:
    """'Figure 2' when text is a figure/table caption ('' when not); body sentences such as
    'Table 2 shows ...' are only captions when they sit next to a picture or table."""
    match = CAPTION_RE.match(text or "")
    if not match or len((text or "").split()) > 60:
        return ""
    return match.group("label").strip()


def _is_object(element) -> bool:
    if element is None:
        return False
    if element.tag == qn("w:tbl"):
        return True
    if element.tag == qn("w:p"):
        pictures = any(True for _ in element.iter(qn("w:drawing"))) or any(True for _ in element.iter(qn("w:pict")))
        equation = any(True for _ in element.iter("{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath"))
        return (pictures or equation) and not "".join(t.text or "" for t in element.iter(qn("w:t"))).strip()
    return False


def _sibling(element, step: int):
    """The next (step=1) or previous (step=-1) paragraph or table, skipping bookmarks and the like."""
    node = element.getnext() if step > 0 else element.getprevious()
    while node is not None and node.tag not in (qn("w:p"), qn("w:tbl")):
        node = node.getnext() if step > 0 else node.getprevious()
    return node


def _keep_next(element) -> None:
    """Keep this paragraph (or every paragraph of this table) on the same page as what follows."""
    paragraphs = [element] if element.tag == qn("w:p") else list(element.iter(qn("w:p")))
    for p in paragraphs:
        p_pr = p.get_or_add_pPr()
        if p_pr.find(qn("w:keepNext")) is None:
            p_pr.insert(0, OxmlElement("w:keepNext"))


def _rows_together(table) -> None:
    for row in table.findall(qn("w:tr")):
        tr_pr = row.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = OxmlElement("w:trPr")
            row.insert(0, tr_pr)
        if tr_pr.find(qn("w:cantSplit")) is None:
            tr_pr.append(OxmlElement("w:cantSplit"))


def style_captions(document, layout: LayoutSettings) -> int:
    """Style captions of pictures and tables and keep each one on the same page as its object."""
    count = 0
    heading_rgb = _rgb(layout.heading_color)
    for p in list(document.paragraphs):
        text = p.text.strip()
        label = caption_label(text)
        if not label:
            continue
        before, after = _sibling(p._p, -1), _sibling(p._p, 1)
        if _is_object(p._p) or _has_content_other_than_text(p):
            before = after = None                     # picture and caption in one paragraph
        is_table_word = bool(re.match(r"\s*(Table|Tab\.|പട്ടിക|सारणी|तालिका)", text, re.IGNORECASE))
        target_after = _is_object(after) and (is_table_word or not _is_object(before))
        target_before = _is_object(before) and not target_after
        separated = bool(CAPTION_RE.match(text).group("sep").strip())
        if not (target_after or target_before or (separated and len(text.split()) <= 25)):
            continue
        count += 1
        fmt = p.paragraph_format
        fmt.first_line_indent = None
        fmt.left_indent = fmt.right_indent = None
        fmt.line_spacing_rule = WD_LINE_SPACING.SINGLE
        fmt.space_before = Pt(4 if target_before else 8)
        fmt.space_after = Pt(8 if target_before else 4)
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if target_after:
            _keep_next(p._p)                         # caption above its table or picture
        elif target_before:
            if before.tag == qn("w:tbl"):
                rows = before.findall(qn("w:tr"))
                if rows:
                    _keep_next(rows[-1])             # last table row stays with the caption below it
            else:
                _keep_next(before)                   # picture stays with the caption below it
        if target_after and after.tag == qn("w:tbl") or target_before and before.tag == qn("w:tbl"):
            table = after if target_after else before
            rows = table.findall(qn("w:tr"))
            if len(rows) <= 25:
                _rows_together(table)
            if len(rows) <= 15:
                for row in rows[:-1]:
                    _keep_next(row)                  # a short table is not split across pages
        # Smaller type, the label in bold in the heading colour.
        size = max(layout.abstract_pt, 7)
        label_end = len(p.text) - len(p.text.lstrip()) + len(label)
        done = 0
        for run in list(p.runs):
            length = len(run.text or "")
            if done < label_end < done + length:
                # Split the run so only "Figure 1" is bold.
                cut = label_end - done
                rest = deepcopy(run._r)
                run._r.addnext(rest)
                head_text, tail_text = run.text[:cut], run.text[cut:]
                run.text = head_text
                Run(rest, p).text = tail_text
                length = cut
            done += length
        done = 0
        for run in p.runs:
            run.font.size = Pt(size)
            run.font.italic = None
            if done < label_end:
                run.font.bold = run.font.cs_bold = True       # cs: Malayalam and Devanagari
                run.font.color.rgb = heading_rgb
            else:
                run.font.bold = run.font.cs_bold = None
            done += len(run.text or "")
    return count


def _put_before(parent, child, later_tags) -> None:
    """Insert child before the first existing element named in later_tags (Word's element order)."""
    for node in parent:
        if node.tag in {qn(t) for t in later_tags}:
            node.addprevious(child)
            return
    parent.append(child)


def _bold(run_pr) -> None:
    if run_pr.find(qn("w:b")) is None:
        _put_before(run_pr, OxmlElement("w:b"), ("w:bCs", "w:i", "w:iCs", "w:caps", "w:smallCaps", "w:strike",
                                                 "w:dstrike", "w:outline", "w:shadow", "w:emboss", "w:imprint",
                                                 "w:noProof", "w:snapToGrid", "w:vanish", "w:webHidden",
                                                 "w:color", "w:spacing", "w:w", "w:kern", "w:position", "w:sz",
                                                 "w:szCs", "w:highlight", "w:u", "w:effect", "w:bdr", "w:shd",
                                                 "w:fitText", "w:vertAlign", "w:rtl", "w:cs", "w:em", "w:lang",
                                                 "w:eastAsianLayout", "w:specVanish", "w:oMath"))


TC_AFTER_BORDERS = ("w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText", "w:vAlign", "w:hideMark")


def _tint(colour: str, share: float) -> str:
    value = (colour or "#17324D").lstrip("#")
    try:
        rgb = [int(value[i:i + 2], 16) for i in (0, 2, 4)]
    except ValueError:
        rgb = [0x17, 0x32, 0x4D]
    return "".join(f"{round(c + (255 - c) * share):02X}" for c in rgb)


def style_tables(document, layout: LayoutSettings) -> int:
    """One table look for the whole issue: lines, a shaded header row repeated on each page."""
    style = getattr(layout, "table_style", "shaded") or "shaded"
    if style == "keep":
        return 0
    line = _tint(layout.heading_color, 0.35)
    fill = _tint(layout.heading_color, 0.88)
    count = 0
    for table in list(document.element.body.iter(qn("w:tbl"))):
        rows = table.findall(qn("w:tr"))
        if len(rows) < 2 or table_columns(table) < 2:
            continue                                  # one-row or one-column tables are layout, not data
        count += 1
        if len(rows) <= 15:                           # short tables stay on one page
            _rows_together(table)
            for row in rows[:-1]:
                _keep_next(row)
        tbl_pr = table.find(qn("w:tblPr"))
        if tbl_pr is None:
            tbl_pr = OxmlElement("w:tblPr")
            table.insert(0, tbl_pr)
        for old in tbl_pr.findall(qn("w:tblBorders")):
            tbl_pr.remove(old)
        borders = OxmlElement("w:tblBorders")
        sides = {"shaded": ("top", "left", "bottom", "right", "insideH", "insideV"),
                 "grid": ("top", "left", "bottom", "right", "insideH", "insideV"),
                 "lines": ("top", "bottom")}[style]
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            edge = OxmlElement(f"w:{side}")
            if side in sides:
                edge.set(qn("w:val"), "single")
                edge.set(qn("w:sz"), "8" if style == "lines" else "4")
                edge.set(qn("w:color"), line)
            else:
                edge.set(qn("w:val"), "nil")
            edge.set(qn("w:space"), "0")
            borders.append(edge)
        _put_before(tbl_pr, borders, ("w:shd", "w:tblLayout", "w:tblCellMar", "w:tblLook", "w:tblCaption",
                                      "w:tblDescription"))
        for cell in table.iter(qn("w:tc")):
            tc_pr = cell.find(qn("w:tcPr"))
            if tc_pr is not None:
                for old in tc_pr.findall(qn("w:tcBorders")):
                    tc_pr.remove(old)
                for old in tc_pr.findall(qn("w:shd")):
                    tc_pr.remove(old)
        header = rows[0]
        tr_pr = header.find(qn("w:trPr"))
        if tr_pr is None:
            tr_pr = OxmlElement("w:trPr")
            header.insert(0, tr_pr)
        if tr_pr.find(qn("w:tblHeader")) is None:
            tr_pr.append(OxmlElement("w:tblHeader"))     # repeated at the top of each page
        for cell in header.findall(qn("w:tc")):
            if style == "shaded":
                tc_pr = cell.find(qn("w:tcPr"))
                if tc_pr is None:
                    tc_pr = OxmlElement("w:tcPr")
                    cell.insert(0, tc_pr)
                shd = OxmlElement("w:shd")
                shd.set(qn("w:val"), "clear")
                shd.set(qn("w:color"), "auto")
                shd.set(qn("w:fill"), fill)
                _put_before(tc_pr, shd, TC_AFTER_BORDERS[1:])
            if style == "lines":
                tc_pr = cell.find(qn("w:tcPr"))
                if tc_pr is None:
                    tc_pr = OxmlElement("w:tcPr")
                    cell.insert(0, tc_pr)
                cell_borders = OxmlElement("w:tcBorders")
                bottom = OxmlElement("w:bottom")
                for key, value in (("val", "single"), ("sz", "4"), ("color", line), ("space", "0")):
                    bottom.set(qn(f"w:{key}"), value)
                cell_borders.append(bottom)
                _put_before(tc_pr, cell_borders, TC_AFTER_BORDERS)
            for run in cell.iter(qn("w:r")):
                run_pr = run.find(qn("w:rPr"))
                if run_pr is None:
                    run_pr = OxmlElement("w:rPr")
                    run.insert(0, run_pr)
                _bold(run_pr)
                if run_pr.find(qn("w:bCs")) is None:
                    run_pr.find(qn("w:b")).addnext(OxmlElement("w:bCs"))
    return count


def prepare_word(source: Path, target: Path, article: Article, layout: LayoutSettings) -> Path:
    """Write the laid-out Word copy that LibreOffice turns into the article PDF."""
    document = Document(str(source))
    target_width, target_height = PAPER_SIZES_MM[layout.page_size]
    first_section = document.sections[0] if document.sections else None
    source_scale = 1.0
    if first_section and first_section.page_width and first_section.page_height:
        source_width, source_height = first_section.page_width.mm, first_section.page_height.mm
        if source_width > source_height:
            target_width, target_height = target_height, target_width
        if source_width > 0 and source_height > 0:
            source_scale = min(1.0, target_width / source_width, target_height / source_height)
    setup_pages(document, layout)
    fit_images_and_tables(document, layout, source_scale)
    apply_reference_edits(document, article)
    journal_mode = article.mode == MODE_JOURNAL or layout.enforce_journal_typography
    if journal_mode:
        style_tables(document, layout)                     # before the first page adds its own tables
        restyle(document, apply_reviewed_blocks(document, article), layout)
        if getattr(layout, "style_captions", True):
            style_captions(document, layout)
    else:
        align_body_paragraphs(document, article, layout)
    apply_alt_texts(document, article.alt_texts)
    shrink_wide_tables(document, layout)
    full_width_tables(document, layout, LANDSCAPE_TABLE_COLUMNS if article.landscape_tables else None)
    if article.landscape_tables:
        landscape_wide_tables(document, layout)
    target.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(target))
    return target
