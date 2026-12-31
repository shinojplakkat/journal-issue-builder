"""Designed covers for the journal templates (see settings/templates.py).

A cover is drawn in two kinds of layer:
- shapes, colour areas and pictures, drawn with ReportLab;
- text boxes, each a tiny Word page of exactly the box size made into PDF by
  LibreOffice, so any script (Malayalam included) prints correctly.

Text that does not fit its box is reported instead of being cut silently.
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Mm, Pt, RGBColor
from pikepdf import Pdf
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..builder.word_layout import set_run_font
from ..pdfops import compose
from ..pdfops.compose import Layer
from ..pdfops.inspect import PT_PER_MM
from ..settings.defaults import PAPER_SIZES_MM
from ..settings.designs import palette
from ..settings.models import Article, IssueSettings, JournalSettings
from ..tools import libreoffice

STYLES = ("classic", "contemporary", "research", "minimal", "heritage", "photo")
STYLE_NAMES = {
    "classic": "Classic: picture with a colour band at the top",
    "contemporary": "Contemporary: side stripe, framed picture, colour foot",
    "research": "Research: title band and the contents on the front",
    "minimal": "Minimal: white, large type, no picture",
    "heritage": "Heritage: framed border, centred, picture in a panel",
    "photo": "Full photograph: picture over the whole cover, title at the foot",
}
# What each side can show; ticked by default.
COVER_PARTS = {
    "front_logo": "Front: journal logo",
    "front_tagline": "Front: tagline",
    "front_issue_title": "Front: issue title (special issue name)",
    "front_issue": "Front: volume, issue, month and year",
    "front_issn": "Front: ISSN",
    "front_publisher": "Front: publisher",
    "front_contents": "Front: 'In this issue' list (where the design has room)",
    "back_about": "Back: about the journal / aims and scope",
    "back_contents": "Back: 'In this issue' list",
    "back_notes": "Back: notes for authors (where the design has room)",
    "back_issn": "Back: ISSN",
    "back_contact": "Back: website, e-mail and publisher",
}
ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
         "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}


def _mm(v: float) -> float:
    return v * PT_PER_MM


@dataclass
class Line:
    text: str
    size: float
    bold: bool = False
    italic: bool = False
    colour: str = "#FFFFFF"
    align: str = "left"
    font: str = ""
    before: float = 0
    after: float = 2


@dataclass
class TextBox:
    name: str
    x: float          # mm from the left edge
    y: float          # mm from the BOTTOM edge (PDF convention)
    w: float
    h: float
    lines: list[Line] = field(default_factory=list)


@dataclass
class Design:
    """Everything one side of the cover needs."""

    background: str
    shapes: list = field(default_factory=list)   # callables (canvas, w_pt, h_pt)
    boxes: list[TextBox] = field(default_factory=list)


def _box_document(box: TextBox, body_font: str, indic_font: str, target: Path) -> Path:
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Mm(box.w), Mm(box.h)
    for side in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, side, Mm(0))
    section.header_distance = section.footer_distance = Mm(0)
    first = True
    for line in box.lines:
        if not line.text:
            continue
        p = doc.paragraphs[0] if first and doc.paragraphs else doc.add_paragraph()
        first = False
        p.alignment = ALIGN.get(line.align, WD_ALIGN_PARAGRAPH.LEFT)
        p.paragraph_format.space_before = Pt(line.before)
        p.paragraph_format.space_after = Pt(line.after)
        p.paragraph_format.line_spacing = 1.05
        run = p.add_run(line.text)
        set_run_font(run, line.font or body_font, line.size, indic_font)
        run.font.bold = run.font.cs_bold = line.bold              # cs: Malayalam and Devanagari
        run.font.italic = run.font.cs_italic = line.italic
        run.font.color.rgb = RGBColor.from_string(line.colour.lstrip("#").upper())
    if first:  # an empty box still needs one paragraph
        doc.add_paragraph(" ")
    doc.save(str(target))
    return target


def _shapes_pdf(design: Design, width_mm: float, height_mm: float) -> bytes:
    buffer = io.BytesIO()
    w, h = _mm(width_mm), _mm(height_mm)
    c = canvas.Canvas(buffer, pagesize=(w, h))
    c.setFillColor(HexColor(design.background))
    c.rect(0, 0, w, h, stroke=0, fill=1)
    for draw in design.shapes:
        c.saveState()
        draw(c, w, h)
        c.restoreState()
    c.showPage()
    c.save()
    return buffer.getvalue()


def _picture(path: Path | None, x: float, y: float, w: float, h: float):
    """Draw a picture filling the box (mm), cropped to its shape."""
    def draw(c, *_):
        if path is None or not Path(path).is_file():
            return
        reader = ImageReader(str(path))
        iw, ih = reader.getSize()
        bx, by, bw, bh = _mm(x), _mm(y), _mm(w), _mm(h)
        scale = max(bw / iw, bh / ih)
        dw, dh = iw * scale, ih * scale
        clip = c.beginPath()
        clip.rect(bx, by, bw, bh)
        c.clipPath(clip, stroke=0, fill=0)
        c.drawImage(reader, bx + (bw - dw) / 2, by + (bh - dh) / 2, dw, dh)
    return draw


def _rect(colour: str, x: float, y: float, w: float, h: float, alpha: float = 1.0):
    def draw(c, *_):
        c.setFillColor(HexColor(colour), alpha=alpha)
        c.rect(_mm(x), _mm(y), _mm(w), _mm(h), stroke=0, fill=1)
    return draw


def _logo(path: Path | None, x: float, y: float, size: float):
    """The logo in a size x size (mm) square, centred in it. build_covers swaps the
    file for one prepared for the place (own shape, colour, outline)."""
    def draw(c, *_):
        source = draw.prepared or draw.path
        if source is None or not Path(source).is_file():
            return
        reader = ImageReader(str(source))
        iw, ih = reader.getSize()
        scale = min(_mm(size) / iw, _mm(size) / ih)
        dw, dh = iw * scale, ih * scale
        c.drawImage(reader, _mm(x) + (_mm(size) - dw) / 2, _mm(y) + (_mm(size) - dh) / 2, dw, dh, mask="auto")
    draw.is_logo = True
    draw.path, draw.prepared, draw.box = path, None, (x, y, size)
    return draw


def _background_under(design: Design, width_mm: float, height_mm: float, box: tuple) -> str:
    """The average colour under a box of the design's shapes (logos left out)."""
    import pypdfium2 as pdfium

    shapes = Design(background=design.background,
                    shapes=[f for f in design.shapes if not getattr(f, "is_logo", False)])
    pdf = pdfium.PdfDocument(_shapes_pdf(shapes, width_mm, height_mm))
    try:
        scale = 2.0
        image = pdf[0].render(scale=scale).to_pil().convert("RGB")
    finally:
        pdf.close()
    x, y, size = box
    px = lambda mm: int(_mm(mm) * scale)
    top = image.height - px(y + size)
    crop = image.crop((max(0, px(x)), max(0, top), min(image.width, px(x + size)),
                       min(image.height, image.height - px(y))))
    if crop.width < 1 or crop.height < 1:
        return design.background
    r, g, b = crop.resize((1, 1)).getpixel((0, 0))
    return f"#{r:02X}{g:02X}{b:02X}"


def prepare_logos(design: Design, side: str, journal: JournalSettings, width_mm: float, height_mm: float) -> None:
    from ..logo import for_place

    for shape in design.shapes:
        if getattr(shape, "is_logo", False) and shape.path is not None:
            try:
                background = _background_under(design, width_mm, height_mm, shape.box)
            except Exception:
                background = design.background
            shape.prepared = for_place(journal, side, Path(shape.path), background)


def _issn(journal: JournalSettings) -> str:
    from ..settings.issn import issn_line

    return issn_line(journal)


def _issue_line(issue: IssueSettings, journal: JournalSettings | None = None) -> str:
    from ..settings.labels import issue_line

    return issue_line(journal, issue, "  ·  ")


def _label(key: str, journal: JournalSettings, issue: IssueSettings) -> str:
    from ..settings.labels import label

    return label(key, journal, issue)


def _contents_lines(articles: list[Article], colour: str, size: float, limit: int = 6,
                    align: str = "left") -> list[Line]:
    lines: list[Line] = []
    for article in articles[:limit]:
        lines.append(Line(article.title or article.source_name, size, bold=True, colour=colour,
                          align=align, before=4, after=0))
        if article.author_names:
            lines.append(Line(article.author_names, size - 1, italic=True, colour=colour, align=align, after=1))
    if len(articles) > limit:
        lines.append(Line(f"and {len(articles) - limit} more", size - 1, italic=True, colour=colour,
                          align=align, before=3))
    return lines


# --------------------------------------------------------------------------- the three designs

def designs(style: str, journal: JournalSettings, issue: IssueSettings, articles: list[Article],
            front_picture: Path | None, back_picture: Path | None, logo: Path | None) -> tuple[Design, Design]:
    W, H = PAPER_SIZES_MM[issue.layout.page_size]
    primary, accent, pale = palette(journal)
    title_colour = journal.cover_title_color if len(journal.cover_title_color or "") == 7 else "#FFFFFF"
    head = journal.cover_title_font or issue.layout.heading_font
    k = W / 152.4  # sizes scale with the page width (designed at 6 x 9 in)
    m = 12 * k     # outer margin
    parts = getattr(journal, "cover_parts", {}) or {}

    def show(key: str) -> bool:
        return bool(parts.get(key, True))

    titles = [a for a in articles if a.import_status == "ok"]
    front_titles = titles if show("front_contents") else []
    back_titles = titles if show("back_contents") else []
    if not show("front_logo"):
        logo = None
    tagline = journal.cover_tagline if journal.cover_show_tagline and show("front_tagline") else ""
    issue_title = issue.title if show("front_issue_title") else ""
    issue_line = _issue_line(issue, journal) if show("front_issue") else ""
    front_issn = _issn(journal) if show("front_issn") else ""
    publisher = journal.publisher if show("front_publisher") else ""
    about = (journal.back_cover_text or journal.aims_scope) if show("back_about") else ""
    notes_text = journal.notes_for_authors if show("back_notes") else ""
    back_issn = _issn(journal) if show("back_issn") else ""
    website = journal.website if show("back_contact") else ""
    email = journal.email if show("back_contact") else ""
    back_publisher = journal.publisher if show("back_contact") else ""

    def heading(text: str, body: str, *args, **kwargs) -> Line:
        """A heading line that disappears with its text."""
        return Line(text if body else "", *args, **kwargs)

    heading.label = lambda key: _label(key, journal, issue)

    if style == "classic":
        band_h = H * 0.36
        front = Design(background=primary, shapes=[
            _picture(front_picture, 0, 0, W, H),
            _rect(primary, 0, H - band_h, W, band_h, 0.94),
            _rect(accent, m, H - band_h + 9 * k, W - 2 * m, 0.6 * k),
            _rect(primary, 0, 0, W, 16 * k, 0.94),
        ])
        if logo:
            front.shapes.append(_logo(logo, W / 2 - 8 * k, H - 22 * k, 16 * k))
        top = 26 * k if logo else 12 * k
        front.boxes = [
            TextBox("front_title", m, H - band_h + 11 * k, W - 2 * m, band_h - 11 * k - top, [
                Line(journal.title, 22 * k, bold=True, colour=title_colour, align="center", font=head, after=6),
                Line(tagline, 9 * k, italic=True, colour="#F3E9D6", align="center", after=4),
                Line(front_issn, 7 * k, colour="#F3E9D6", align="center"),
            ]),
            TextBox("front_issue", m, H - band_h + 1.5 * k, W - 2 * m, 7.5 * k, [
                Line(issue_line, 8.5 * k, colour=title_colour, align="center")]),
            TextBox("front_foot", m, 3 * k, W - 2 * m, 11 * k, [
                Line(issue_title, 9 * k, italic=True, colour="#FFFFFF", align="center", after=1),
                Line(publisher, 7.5 * k, colour="#E8DCC6", align="center")]),
        ]
        back = Design(background=pale, shapes=[_rect(primary, 0, 0, W, 22 * k), _rect(accent, m, H - 14 * k, W - 2 * m, 0.5 * k)])
        back.boxes = [
            TextBox("back_main", m, 26 * k, W - 2 * m, H - 44 * k, [
                Line(journal.title, 12 * k, bold=True, colour=primary, align="center", font=head, after=6),
                heading(_label("in_this_issue", journal, issue), back_titles, 9 * k, bold=True, colour=primary, align="left", before=4,
                        after=1),
                *_contents_lines(back_titles, "#222222", 8 * k),
                heading(_label("about_journal", journal, issue), about, 9 * k, bold=True, colour=primary, before=10, after=1),
                Line(about, 7.5 * k, colour="#333333", align="justify"),
            ]),
            TextBox("back_foot", m, 3 * k, W - 2 * m, 17 * k, [
                Line(back_issn, 7 * k, colour="#FFFFFF", align="center", after=1),
                Line("  ·  ".join(x for x in (back_publisher, website) if x), 7 * k, colour="#FFFFFF",
                     align="center")]),
        ]
        return front, back

    if style == "contemporary":
        front = Design(background=pale, shapes=[
            _rect(primary, 0, 0, 5 * k, H),
            _picture(front_picture, m + 3 * k, H * 0.22, W - 2 * m - 3 * k, H * 0.40),
            _rect(accent, m + 3 * k, 0, W - m - 3 * k, H * 0.17),
        ])
        if logo:
            front.shapes.append(_logo(logo, W - m - 14 * k, H - 22 * k, 14 * k))
        front.boxes = [
            TextBox("front_title", m + 3 * k, H * 0.64, W - 2 * m - 3 * k - (16 * k if logo else 0), H * 0.33, [
                Line(journal.title, 24 * k, bold=True, colour=primary, align="left", font=head, after=6),
                Line(tagline, 9 * k, colour=accent, align="left", font=head, after=3),
                Line(front_issn, 7 * k, colour=primary, align="left", font=head)]),
            TextBox("front_issue", m + 7 * k, 4 * k, W - 2 * m - 7 * k, H * 0.17 - 8 * k, [
                Line(issue_title, 10 * k, bold=True, colour="#FFFFFF", align="left", font=head, after=2),
                Line(issue_line, 9 * k, colour="#FFFFFF", align="left", font=head, after=2),
                Line(publisher, 7.5 * k, colour="#FFFFFF", align="left", font=head)]),
        ]
        back = Design(background=primary, shapes=[_rect(accent, 0, H - 6 * k, W, 6 * k)])
        back.boxes = [
            TextBox("back_main", m, 30 * k, W - 2 * m, H - 46 * k, [
                heading(_label("about_journal", journal, issue), about, 10 * k, bold=True, colour="#FFFFFF", font=head, after=2),
                Line(about, 8 * k, colour="#E6EEF0", after=8),
                heading(_label("in_this_issue", journal, issue), back_titles, 10 * k, bold=True, colour="#FFFFFF", font=head, after=1),
                *_contents_lines(back_titles, "#FFFFFF", 8 * k)]),
            TextBox("back_foot", m, 6 * k, W - 2 * m, 20 * k, [
                Line(back_issn, 7.5 * k, colour="#FFFFFF", after=1),
                Line(website, 7.5 * k, colour="#FFFFFF", after=1),
                Line(email, 7.5 * k, colour="#FFFFFF")]),
        ]
        return front, back

    if style == "minimal":
        return _minimal(journal, W, H, k, m, primary, accent, head, logo, tagline, issue_title, issue_line,
                        front_issn, publisher, front_titles, back_titles, about, back_issn, website, email,
                        back_publisher, heading)
    if style == "heritage":
        return _heritage(journal, W, H, k, m, primary, accent, pale, head, logo, front_picture, tagline,
                         issue_title, issue_line, front_issn, publisher, back_titles, about, back_issn, website,
                         email, back_publisher, heading)
    if style == "photo":
        return _photo(journal, W, H, k, m, primary, accent, title_colour, head, logo, front_picture, tagline,
                      issue_title, issue_line, front_issn, publisher, back_titles, about, back_issn, website,
                      email, back_publisher, heading)

    # research: contents on the front cover, science-journal style
    band_h = 34 * k
    front = Design(background="#FFFFFF", shapes=[
        _rect(primary, 0, H - band_h, W, band_h),
        _rect(accent, 0, H - band_h - 2 * k, W, 2 * k),
        _picture(front_picture, m, H * 0.44, W - 2 * m, H - band_h - 10 * k - H * 0.44),
        _rect(primary, 0, 0, W, 10 * k),
    ])
    if logo:
        front.shapes.append(_logo(logo, W - m - 16 * k, H - band_h + 9 * k, 16 * k))
    front.boxes = [
        TextBox("front_title", m, H - band_h + 4 * k, W - 2 * m - (19 * k if logo else 0), band_h - 8 * k, [
            Line(journal.title, 17 * k, bold=True, colour=title_colour, align="left", font=head, after=3),
            Line(front_issn, 7 * k, colour="#D9E6F2", align="left", font=head)]),
        TextBox("front_issue", m, H * 0.44 - 9 * k, W - 2 * m, 8 * k, [
            Line("   ".join(x for x in (issue_line, issue_title) if x), 9 * k, bold=True, colour=primary,
                 align="left", font=head)]),
        TextBox("front_contents", m, 13 * k, W - 2 * m, H * 0.44 - 24 * k, [
            heading(_label("in_this_issue", journal, issue), front_titles, 10 * k, bold=True, colour=accent, font=head, after=1),
            *_contents_lines(front_titles, "#1A1A1A", 8.5 * k, limit=7),
            Line(tagline if not front_titles else "", 10 * k, italic=True, colour=primary, font=head)]),
        TextBox("front_foot", m, 2 * k, W - 2 * m, 7 * k, [
            Line(publisher, 7 * k, colour="#FFFFFF", align="right", font=head)]),
    ]
    back = Design(background="#FFFFFF", shapes=[_rect(primary, 0, 0, W, 18 * k), _rect(accent, m, H - 12 * k, W - 2 * m, 1 * k)])
    back.boxes = [
        TextBox("back_main", m, 22 * k, W - 2 * m, H - 38 * k, [
            Line(journal.title, 13 * k, bold=True, colour=primary, font=head, after=6),
            heading(_label("aims_scope", journal, issue), about, 9.5 * k, bold=True, colour=accent, font=head, after=1),
            Line(about, 8 * k, colour="#222222", after=8),
            heading(_label("notes_for_authors", journal, issue), notes_text, 9.5 * k, bold=True, colour=accent, font=head, after=1),
            Line(notes_text, 8 * k, colour="#222222", after=8),
            heading(_label("in_this_issue", journal, issue), back_titles if not front_titles else [], 9.5 * k, bold=True, colour=accent,
                    font=head, after=1),
            *(_contents_lines(back_titles, "#222222", 8 * k) if not front_titles else [])]),
        TextBox("back_foot", m, 3 * k, W - 2 * m, 13 * k, [
            Line(back_issn, 7.5 * k, colour="#FFFFFF", after=1),
            Line("  ·  ".join(x for x in (website, email) if x), 7.5 * k, colour="#FFFFFF")]),
    ]
    return front, back


def _back_common(journal, W, H, k, m, primary, accent, head, back_titles, about, back_issn, website, email,
                 back_publisher, heading, *, background="#FFFFFF", text="#222222", strong=None,
                 foot_colour=None) -> Design:
    strong = strong or primary
    foot_colour = foot_colour or primary
    back = Design(background=background, shapes=[_rect(foot_colour, 0, 0, W, 18 * k)])
    back.boxes = [
        TextBox("back_main", m, 24 * k, W - 2 * m, H - 40 * k, [
            Line(journal.title, 12 * k, bold=True, colour=strong, align="center", font=head, after=8),
            heading(heading.label("about_journal"), about, 9 * k, bold=True, colour=strong, font=head, after=1),
            Line(about, 7.5 * k, colour=text, align="justify", after=8),
            heading(heading.label("in_this_issue"), back_titles, 9 * k, bold=True, colour=strong, font=head, after=1),
            *_contents_lines(back_titles, text, 8 * k)]),
        TextBox("back_foot", m, 3 * k, W - 2 * m, 13 * k, [
            Line(back_issn, 7 * k, colour="#FFFFFF", align="center", after=1),
            Line("  ·  ".join(x for x in (back_publisher, website, email) if x), 7 * k, colour="#FFFFFF",
                 align="center")]),
    ]
    return back


def _minimal(journal, W, H, k, m, primary, accent, head, logo, tagline, issue_title, issue_line, front_issn,
             publisher, front_titles, back_titles, about, back_issn, website, email, back_publisher, heading):
    """White cover, large type, one coloured rule; no picture."""
    front = Design(background="#FFFFFF", shapes=[_rect(accent, m, H * 0.52, 30 * k, 1.6 * k),
                                                _rect(primary, m, 14 * k, W - 2 * m, 0.4 * k)])
    if logo:
        front.shapes.append(_logo(logo, m, H - 26 * k, 13 * k))
    front.boxes = [
        TextBox("front_title", m, H * 0.54, W - 2 * m, (H - 30 * k if logo else H * 0.90) - H * 0.54, [
            Line(journal.title, 28 * k, bold=True, colour=primary, align="left", font=head, after=8),
            Line(tagline, 10 * k, colour="#555555", align="left", font=head)]),
        TextBox("front_issue", m, H * 0.30, W - 2 * m, H * 0.20, [
            Line(issue_title, 13 * k, italic=True, colour=accent, align="left", after=4),
            Line(issue_line, 10 * k, colour=primary, align="left", font=head)]),
        TextBox("front_foot", m, 3 * k, W - 2 * m, 10 * k, [
            Line("   ".join(x for x in (publisher, front_issn) if x), 7.5 * k, colour="#444444", align="left",
                 font=head)]),
    ]
    back = _back_common(journal, W, H, k, m, primary, accent, head, back_titles, about, back_issn, website, email,
                        back_publisher, heading)
    return front, back


def _frame(colour: str, inset: float, width: float):
    def draw(c, w, h):
        c.setStrokeColor(HexColor(colour))
        c.setLineWidth(_mm(width))
        c.rect(_mm(inset), _mm(inset), w - 2 * _mm(inset), h - 2 * _mm(inset), stroke=1, fill=0)
    return draw


def _heritage(journal, W, H, k, m, primary, accent, pale, head, logo, front_picture, tagline, issue_title,
              issue_line, front_issn, publisher, back_titles, about, back_issn, website, email, back_publisher,
              heading):
    """A deep colour with a double gold-style frame; centred text; picture in a panel."""
    gold = accent
    front = Design(background=primary, shapes=[_frame(gold, 6 * k, 0.8 * k), _frame(gold, 8.5 * k, 0.3 * k)])
    if front_picture is not None and Path(front_picture).is_file():
        front.shapes += [
            _rect(gold, W * 0.18 - 0.8 * k, H * 0.30 - 0.8 * k, W * 0.64 + 1.6 * k, H * 0.30 + 1.6 * k),
            _picture(front_picture, W * 0.18, H * 0.30, W * 0.64, H * 0.30)]
    else:
        front.shapes += [_rect(gold, W * 0.35, H * 0.45, W * 0.30, 0.6 * k),
                         _rect(gold, W * 0.42, H * 0.43, W * 0.16, 0.3 * k)]
    if logo:
        front.shapes.append(_logo(logo, W / 2 - 7 * k, H - 30 * k, 14 * k))
    top = 32 * k if logo else 16 * k
    front.boxes = [
        TextBox("front_title", 16 * k, H * 0.63, W - 32 * k, H * 0.37 - top, [
            Line(journal.title, 21 * k, bold=True, colour="#FFFFFF", align="center", font=head, after=5),
            Line(tagline, 9 * k, italic=True, colour=pale, align="center")]),
        TextBox("front_issue", 16 * k, H * 0.12, W - 32 * k, H * 0.16, [
            Line(issue_title, 11 * k, italic=True, colour="#FFFFFF", align="center", after=3),
            Line(issue_line, 9 * k, colour=pale, align="center", after=3),
            Line(front_issn, 7 * k, colour=pale, align="center")]),
        TextBox("front_foot", 16 * k, 12 * k, W - 32 * k, 9 * k, [
            Line(publisher, 7.5 * k, colour=pale, align="center")]),
    ]
    back = Design(background=pale, shapes=[_frame(primary, 6 * k, 0.8 * k), _frame(primary, 8.5 * k, 0.3 * k)])
    back.boxes = [
        TextBox("back_main", 16 * k, 30 * k, W - 32 * k, H - 50 * k, [
            Line(journal.title, 12 * k, bold=True, colour=primary, align="center", font=head, after=8),
            heading(heading.label("about_journal"), about, 9 * k, bold=True, colour=primary, align="center", font=head,
                    after=1),
            Line(about, 7.5 * k, colour="#2A2A2A", align="justify", after=8),
            heading(heading.label("in_this_issue"), back_titles, 9 * k, bold=True, colour=primary, align="center", font=head,
                    after=1),
            *_contents_lines(back_titles, "#2A2A2A", 8 * k, align="center")]),
        TextBox("back_foot", 16 * k, 12 * k, W - 32 * k, 16 * k, [
            Line(back_issn, 7 * k, colour=primary, align="center", after=1),
            Line("  ·  ".join(x for x in (back_publisher, website, email) if x), 7 * k, colour=primary,
                 align="center")]),
    ]
    return front, back


def _photo(journal, W, H, k, m, primary, accent, title_colour, head, logo, front_picture, tagline, issue_title,
           issue_line, front_issn, publisher, back_titles, about, back_issn, website, email, back_publisher,
           heading):
    """The picture fills the cover; the title sits on a dark band at the foot."""
    band = H * 0.30
    front = Design(background=primary, shapes=[
        _picture(front_picture, 0, 0, W, H),
        _rect("#000000", 0, 0, W, band, 0.62),
        _rect(accent, m, band - 2 * k, 26 * k, 1.2 * k),
    ])
    if logo:
        front.shapes.append(_logo(logo, W - m - 14 * k, H - 22 * k, 14 * k))
    front.boxes = [
        TextBox("front_title", m, band * 0.36, W - 2 * m, band * 0.60, [
            Line(journal.title, 22 * k, bold=True, colour=title_colour, align="left", font=head, after=4),
            Line(tagline, 9 * k, italic=True, colour="#EEEEEE", align="left")]),
        TextBox("front_issue", m, 3 * k, W - 2 * m, band * 0.33, [
            Line(issue_title, 10 * k, bold=True, colour="#FFFFFF", align="left", after=2),
            Line("   ".join(x for x in (issue_line, front_issn) if x), 8 * k, colour="#EEEEEE", align="left",
                 after=1),
            Line(publisher, 7 * k, colour="#DDDDDD", align="left")]),
    ]
    back = _back_common(journal, W, H, k, m, primary, accent, head, back_titles, about, back_issn, website, email,
                        back_publisher, heading)
    return front, back


BACK_DESIGNS = {
    "style": "As in the cover design",
    "about": "About the journal and the contents",
    "contact": "Logo, publisher and address only",
    "notes": "Aims and scope, and notes for authors",
    "picture": "Back picture with a short text band",
}
BACK_LOGO_POSITIONS = {"none": "No logo", "bottom_center": "Bottom centre", "bottom_left": "Bottom left",
                       "bottom_right": "Bottom right"}


def back_cover(journal: JournalSettings, issue: IssueSettings, articles: list[Article], back: Design,
               back_picture: Path | None, logo: Path | None) -> Design:
    """The back cover design chosen on its own, and the logo with the address."""
    W, H = PAPER_SIZES_MM[issue.layout.page_size]
    primary, accent, pale = palette(journal)
    head = journal.cover_title_font or issue.layout.heading_font
    k = W / 152.4
    m = 12 * k
    parts = getattr(journal, "cover_parts", {}) or {}
    show = lambda key: bool(parts.get(key, True))       # noqa: E731
    titles = [a for a in articles if a.import_status == "ok"] if show("back_contents") else []
    about = (journal.back_cover_text or journal.aims_scope) if show("back_about") else ""
    contact = [x for x in (journal.publisher, journal.address, journal.website, journal.email) if x] \
        if show("back_contact") else []
    choice = getattr(journal, "back_design", "style") or "style"
    if choice == "about":
        back = Design(background=pale, shapes=[_rect(primary, 0, 0, W, 20 * k)])
        back.boxes = [TextBox("back_main", m, 30 * k, W - 2 * m, H - 46 * k, [
            Line(journal.title, 13 * k, bold=True, colour=primary, align="center", font=head, after=8),
            Line(_label("about_journal", journal, issue) if about else "", 9.5 * k, bold=True, colour=primary, font=head, after=1),
            Line(about, 8 * k, colour="#222222", align="justify", after=8),
            Line(_label("in_this_issue", journal, issue) if titles else "", 9.5 * k, bold=True, colour=primary, font=head, after=1),
            *_contents_lines(titles, "#222222", 8 * k)]),
            TextBox("back_foot", m, 3 * k, W - 2 * m, 15 * k, [
                Line(_issn(journal) if show("back_issn") else "", 7 * k, colour="#FFFFFF", align="center", after=1),
                Line("  ·  ".join(contact[:1] + contact[2:]), 7 * k, colour="#FFFFFF", align="center")])]
    elif choice == "contact":
        back = Design(background=pale, shapes=[_rect(primary, 0, 0, W, 8 * k), _rect(accent, W / 2 - 15 * k,
                                                                                     H * 0.42, 30 * k, 0.8 * k)])
        back.boxes = [TextBox("back_main", m, H * 0.12, W - 2 * m, H * 0.28, [
            Line(journal.title, 13 * k, bold=True, colour=primary, align="center", font=head, after=6),
            *[Line(line, 9 * k, colour="#333333", align="center", after=2) for line in contact],
            Line(_issn(journal) if show("back_issn") else "", 8 * k, colour="#333333", align="center",
                 before=4)])]
        if logo is not None and getattr(journal, "back_logo_position", "none") == "none":
            back.shapes.append(_logo(logo, W / 2 - 16 * k, H * 0.50, 32 * k))
    elif choice == "notes":
        notes_text = journal.notes_for_authors if show("back_notes") else ""
        back = Design(background="#FFFFFF", shapes=[_rect(primary, 0, H - 10 * k, W, 10 * k),
                                                    _rect(primary, 0, 0, W, 16 * k)])
        back.boxes = [TextBox("back_main", m, 24 * k, W - 2 * m, H - 42 * k, [
            Line(journal.title, 12 * k, bold=True, colour=primary, align="center", font=head, after=8),
            Line(_label("aims_scope", journal, issue) if about else "", 9.5 * k, bold=True, colour=accent, font=head, after=1),
            Line(about, 8 * k, colour="#222222", align="justify", after=8),
            Line("Notes for authors" if notes_text else "", 9.5 * k, bold=True, colour=accent, font=head,
                 after=1),
            Line(notes_text, 8 * k, colour="#222222", align="justify")]),
            TextBox("back_foot", m, 2 * k, W - 2 * m, 12 * k, [
                Line("  ·  ".join(x for x in ([_issn(journal)] if show("back_issn") else []) + contact[2:] if x),
                     7 * k, colour="#FFFFFF", align="center")])]
    elif choice == "picture":
        band = H * 0.26
        back = Design(background=primary, shapes=[_picture(back_picture, 0, 0, W, H),
                                                  _rect("#000000", 0, 0, W, band, 0.6)])
        back.boxes = [TextBox("back_main", m, 4 * k, W - 2 * m, band - 8 * k, [
            Line(journal.title, 12 * k, bold=True, colour="#FFFFFF", align="center", font=head, after=4),
            Line((about[:260] + "…") if len(about) > 260 else about, 7.5 * k, colour="#EEEEEE",
                 align="center", after=4),
            Line("  ·  ".join(contact), 7 * k, colour="#DDDDDD", align="center")])]
    position = getattr(journal, "back_logo_position", "none") or "none"
    if logo is not None and position != "none":
        size = 16 * k
        x = {"bottom_left": m, "bottom_right": W - m - size}.get(position, W / 2 - size / 2)
        foot = max((b.y + b.h for b in back.boxes if b.name == "back_foot"), default=0)
        back.shapes.append(_logo(logo, x, foot + 3 * k, size))
        if journal.address and not any(journal.address in line.text for b in back.boxes for line in b.lines):
            align = {"bottom_left": "left", "bottom_right": "right"}.get(position, "center")
            ax = m if align != "right" else W / 2
            back.boxes.append(TextBox("back_address", ax if align != "center" else m, foot + 3 * k + size + 1 * k,
                                      (W / 2 - m) if align != "center" else W - 2 * m, 9 * k,
                                      [Line(journal.address, 7 * k, colour="#333333", align=align)]))
    return back


def build_covers(style: str, journal: JournalSettings, issue: IssueSettings, articles: list[Article],
                 folder: Path, front_picture: Path | None, back_picture: Path | None,
                 logo: Path | None) -> tuple[Path, Path, list[str]]:
    """Make front.pdf and back.pdf in folder. Returns (front, back, notes)."""
    W, H = PAPER_SIZES_MM[issue.layout.page_size]
    folder.mkdir(parents=True, exist_ok=True)
    front, back = designs(style, journal, issue, articles, front_picture, back_picture, logo)
    if back_picture is not None and Path(back_picture).is_file() \
            and (getattr(journal, "back_design", "style") or "style") == "style":
        back = Design(background="#FFFFFF", shapes=[_picture(back_picture, 0, 0, W, H)])
    back = back_cover(journal, issue, articles, back, back_picture, logo)
    prepare_logos(front, "front", journal, W, H)
    prepare_logos(back, "back", journal, W, H)
    boxes = front.boxes + back.boxes
    sources = {box.name: _box_document(box, issue.layout.body_font, issue.layout.indic_font,
                                       folder / f"{box.name}.docx") for box in boxes}
    done = libreoffice.convert(list(sources.values()), "pdf", folder)
    notes = []
    for box in boxes:
        pdf = done.get(sources[box.name])
        if pdf is None:
            continue
        with Pdf.open(pdf) as opened:
            if len(opened.pages) > 1:
                notes.append(f"Cover text ({box.name.replace('_', ' ')}) is too long for its space and was "
                             "shortened; trim the text in the journal details.")
    targets = []
    for side, design in (("front", front), ("back", back)):
        base = folder / f"{side}_base.pdf"           # kept: the bleed is made from it (no text)
        base.write_bytes(_shapes_pdf(design, W, H))
        layers = [Layer(done[sources[b.name]], rect=(_mm(b.x), _mm(b.y), _mm(b.x + b.w), _mm(b.y + b.h)))
                  for b in design.boxes if sources[b.name] in done]
        target = folder / f"{side}.pdf"
        compose.overlay_page(base, layers, target)
        targets.append(target)
    return targets[0], targets[1], notes
