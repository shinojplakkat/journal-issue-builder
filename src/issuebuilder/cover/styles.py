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

STYLES = ("classic", "contemporary", "research")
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
        run.font.bold = line.bold
        run.font.italic = line.italic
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
    def draw(c, *_):
        if path is None or not Path(path).is_file():
            return
        reader = ImageReader(str(path))
        iw, ih = reader.getSize()
        scale = min(_mm(size) / iw, _mm(size) / ih)
        c.drawImage(reader, _mm(x), _mm(y), iw * scale, ih * scale, mask="auto")
    return draw


def _issn(journal: JournalSettings) -> str:
    parts = [f"ISSN {journal.print_issn} (Print)" if journal.print_issn else "",
             f"ISSN {journal.e_issn} (Online)" if journal.e_issn else ""]
    return "   ".join(p for p in parts if p)


def _issue_line(issue: IssueSettings) -> str:
    return f"Volume {issue.volume}  ·  Issue {issue.number}  ·  {issue.month} {issue.year}"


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
    titles = [a for a in articles if a.import_status == "ok"]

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
                Line(journal.cover_tagline if journal.cover_show_tagline else "", 9 * k, italic=True,
                     colour="#F3E9D6", align="center", after=4),
            ]),
            TextBox("front_issue", m, H - band_h + 1.5 * k, W - 2 * m, 7.5 * k, [
                Line(_issue_line(issue), 8.5 * k, colour=title_colour, align="center")]),
            TextBox("front_foot", m, 3 * k, W - 2 * m, 11 * k, [
                Line(issue.title, 9 * k, italic=True, colour="#FFFFFF", align="center", after=1),
                Line(journal.publisher, 7.5 * k, colour="#E8DCC6", align="center")]),
        ]
        back = Design(background=pale, shapes=[_rect(primary, 0, 0, W, 22 * k), _rect(accent, m, H - 14 * k, W - 2 * m, 0.5 * k)])
        back.boxes = [
            TextBox("back_main", m, 26 * k, W - 2 * m, H - 44 * k, [
                Line(journal.title, 12 * k, bold=True, colour=primary, align="center", font=head, after=6),
                Line("In this issue", 9 * k, bold=True, colour=primary, align="left", before=4, after=1),
                *_contents_lines(titles, "#222222", 8 * k),
                Line("About the journal", 9 * k, bold=True, colour=primary, before=10, after=1),
                Line(journal.back_cover_text or journal.aims_scope, 7.5 * k, colour="#333333", align="justify"),
            ]),
            TextBox("back_foot", m, 3 * k, W - 2 * m, 17 * k, [
                Line(_issn(journal), 7 * k, colour="#FFFFFF", align="center", after=1),
                Line(f"{journal.publisher}  ·  {journal.website}", 7 * k, colour="#FFFFFF", align="center")]),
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
                Line(journal.cover_tagline if journal.cover_show_tagline else "", 9 * k, colour=accent,
                     align="left", font=head)]),
            TextBox("front_issue", m + 3 * k, 4 * k, W - 2 * m - 3 * k, H * 0.17 - 7 * k, [
                Line(issue.title, 10 * k, bold=True, colour="#FFFFFF", align="left", font=head, after=2),
                Line(_issue_line(issue), 9 * k, colour="#FFFFFF", align="left", font=head, after=2),
                Line(journal.publisher, 7.5 * k, colour="#FFFFFF", align="left", font=head)]),
        ]
        back = Design(background=primary, shapes=[_rect(accent, 0, H - 6 * k, W, 6 * k)])
        back.boxes = [
            TextBox("back_main", m, 30 * k, W - 2 * m, H - 46 * k, [
                Line("About the journal", 10 * k, bold=True, colour="#FFFFFF", font=head, after=2),
                Line(journal.back_cover_text or journal.aims_scope, 8 * k, colour="#E6EEF0", after=8),
                Line("In this issue", 10 * k, bold=True, colour="#FFFFFF", font=head, after=1),
                *_contents_lines(titles, "#FFFFFF", 8 * k)]),
            TextBox("back_foot", m, 6 * k, W - 2 * m, 20 * k, [
                Line(_issn(journal), 7.5 * k, colour="#FFFFFF", after=1),
                Line(journal.website, 7.5 * k, colour="#FFFFFF", after=1),
                Line(journal.email, 7.5 * k, colour="#FFFFFF")]),
        ]
        return front, back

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
            Line(_issn(journal), 7 * k, colour="#D9E6F2", align="left", font=head)]),
        TextBox("front_issue", m, H * 0.44 - 9 * k, W - 2 * m, 8 * k, [
            Line(_issue_line(issue), 9 * k, bold=True, colour=primary, align="left", font=head)]),
        TextBox("front_contents", m, 13 * k, W - 2 * m, H * 0.44 - 24 * k, [
            Line("In this issue", 10 * k, bold=True, colour=accent, font=head, after=1),
            *_contents_lines(titles, "#1A1A1A", 8.5 * k, limit=7)]),
        TextBox("front_foot", m, 2 * k, W - 2 * m, 7 * k, [
            Line(journal.publisher, 7 * k, colour="#FFFFFF", align="right", font=head)]),
    ]
    back = Design(background="#FFFFFF", shapes=[_rect(primary, 0, 0, W, 18 * k), _rect(accent, m, H - 12 * k, W - 2 * m, 1 * k)])
    back.boxes = [
        TextBox("back_main", m, 22 * k, W - 2 * m, H - 38 * k, [
            Line(journal.title, 13 * k, bold=True, colour=primary, font=head, after=6),
            Line("Aims and scope", 9.5 * k, bold=True, colour=accent, font=head, after=1),
            Line(journal.back_cover_text or journal.aims_scope, 8 * k, colour="#222222", after=8),
            Line("Instructions for authors", 9.5 * k, bold=True, colour=accent, font=head, after=1),
            Line(journal.notes_for_authors, 8 * k, colour="#222222", after=8)]),
        TextBox("back_foot", m, 3 * k, W - 2 * m, 13 * k, [
            Line(_issn(journal), 7.5 * k, colour="#FFFFFF", after=1),
            Line(f"{journal.website}  ·  {journal.email}", 7.5 * k, colour="#FFFFFF")]),
    ]
    return front, back


def build_covers(style: str, journal: JournalSettings, issue: IssueSettings, articles: list[Article],
                 folder: Path, front_picture: Path | None, back_picture: Path | None,
                 logo: Path | None) -> tuple[Path, Path, list[str]]:
    """Make front.pdf and back.pdf in folder. Returns (front, back, notes)."""
    W, H = PAPER_SIZES_MM[issue.layout.page_size]
    folder.mkdir(parents=True, exist_ok=True)
    front, back = designs(style, journal, issue, articles, front_picture, back_picture, logo)
    if back_picture is not None and Path(back_picture).is_file():
        back = Design(background="#FFFFFF", shapes=[_picture(back_picture, 0, 0, W, H)])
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
        base = folder / f".{side}_shapes.pdf"
        base.write_bytes(_shapes_pdf(design, W, H))
        layers = [Layer(done[sources[b.name]], rect=(_mm(b.x), _mm(b.y), _mm(b.x + b.w), _mm(b.y + b.h)))
                  for b in design.boxes if sources[b.name] in done]
        target = folder / f"{side}.pdf"
        compose.overlay_page(base, layers, target)
        base.unlink(missing_ok=True)
        targets.append(target)
    return targets[0], targets[1], notes
