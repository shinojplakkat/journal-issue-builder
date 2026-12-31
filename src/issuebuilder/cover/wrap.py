"""Cover files (blueprint M9).

- front and back cover pages at the journal's page size (used in the
  electronic issue and in offprints)
- staple mode: one landscape sheet, back cover left, front cover right,
  fold mark in the middle, no spine
- glue mode: flat wrap back | spine | front with bleed, trim and fold marks,
  placed on an A3 sheet; for A4 journals (too wide for A3) separate pages
"""

from __future__ import annotations

import io
import math
import shutil
from dataclasses import dataclass
from pathlib import Path

from pikepdf import Name, Pdf
from reportlab.lib.colors import Color, HexColor, black
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Mm, RGBColor

from ..builder import front_matter as fm
from ..pdfops import compose, merge
from ..pdfops.compose import Layer
from ..pdfops.inspect import PT_PER_MM
from ..pdfops.stamp import SANS, printable, register_fonts
from ..pdfops.imposition import booklet_sheet_mm
from ..settings.defaults import PAPER_SIZES_MM, SHEET_FOR_BOOKLET, PhysicalSettings
from ..settings.load_save import IssueFolder, JournalFolder
from ..settings.models import IssueSettings, JournalSettings
from ..settings.designs import cover_colors, palette
from ..settings.labels import issue_language, issue_line, label as _lbl
from .spine import WrapSize, wrap_size
from .logo import add_logo
from .styles import STYLES, build_covers


def _mm(v: float) -> float:
    return v * PT_PER_MM


@dataclass
class CoverPages:
    front: Path
    back: Path
    front_base: Path | None = None    # the same covers without their text, to fill the bleed
    back_base: Path | None = None
    notes: list = None                # warnings, e.g. cover text that did not fit
    logo: Path | None = None          # journal logo, for the spine

    def __post_init__(self):
        if self.notes is None:
            self.notes = []


def image_page(image: Path, target: Path, width_mm: float, height_mm: float) -> Path:
    """One page filled edge to edge with a picture (centred, cropped if the shape differs)."""
    c = canvas.Canvas(str(target), pagesize=(_mm(width_mm), _mm(height_mm)))
    reader = ImageReader(str(image))
    iw, ih = reader.getSize()
    w, h = _mm(width_mm), _mm(height_mm)
    scale = max(w / iw, h / ih)
    dw, dh = iw * scale, ih * scale
    c.drawImage(reader, (w - dw) / 2, (h - dh) / 2, dw, dh)
    c.showPage()
    c.save()
    return target


def _polygon(c, points, *, fill=False):
    path = c.beginPath()
    path.moveTo(*points[0])
    for point in points[1:]:
        path.lineTo(*point)
    path.close()
    c.drawPath(path, stroke=0 if fill else 1, fill=1 if fill else 0)


def _flower(c, x: float, y: float, radius: float):
    for angle in range(0, 360, 72):
        a = math.radians(angle)
        c.circle(x + math.cos(a) * radius * .62, y + math.sin(a) * radius * .62,
                 radius * .34, stroke=1, fill=0)
    c.circle(x, y, radius * .2, stroke=1, fill=0)


def _leaf(c, x: float, y: float, size: float, angle: float = 0):
    c.saveState()
    c.translate(x, y)
    c.rotate(angle)
    path = c.beginPath()
    path.moveTo(0, 0)
    path.curveTo(size * .35, size * .55, size * .85, size * .45, size, 0)
    path.curveTo(size * .7, -size * .5, size * .25, -size * .35, 0, 0)
    c.drawPath(path, stroke=1, fill=0)
    c.line(0, 0, size * .88, 0)
    c.restoreState()


def _rich_pattern(c, w: float, h: float, pattern: str):
    """Draw named print-safe vector motifs over the selected cover colour."""
    unit = _mm(9)
    primary = [HexColor("#e63946"), HexColor("#f4c430"), HexColor("#2463a6")]
    c.setLineWidth(_mm(.45))
    if pattern == "bauhaus":
        tile = unit * 3
        for row, y in enumerate(range(0, int(h + tile), int(tile))):
            for col, x in enumerate(range(0, int(w + tile), int(tile))):
                c.setFillColor(Color(primary[(row + col) % 3].red, primary[(row + col) % 3].green,
                                     primary[(row + col) % 3].blue, alpha=.55))
                mode = (row + col) % 3
                if mode == 0:
                    c.circle(x + tile * .5, y + tile * .5, tile * .38, stroke=0, fill=1)
                elif mode == 1:
                    _polygon(c, [(x + tile*.5, y + tile*.9), (x + tile*.9, y + tile*.1),
                                 (x + tile*.1, y + tile*.1)], fill=True)
                else:
                    c.rect(x + tile*.15, y + tile*.15, tile*.7, tile*.7, stroke=0, fill=1)
    elif pattern == "swiss_grid":
        step = unit * 1.5
        c.setStrokeColor(Color(1, 1, 1, alpha=.45))
        for x in range(0, int(w + step), int(step)):
            c.setLineWidth(_mm(1.3) if x % int(step * 4) == 0 else _mm(.3))
            c.line(x, 0, x, h)
        for y in range(0, int(h + step), int(step)):
            c.setLineWidth(_mm(1.3) if y % int(step * 4) == 0 else _mm(.3))
            c.line(0, y, w, y)
        c.setFillColor(Color(primary[0].red, primary[0].green, primary[0].blue, alpha=.5))
        c.rect(0, h * .68, w * .28, h * .12, stroke=0, fill=1)
    elif pattern == "tessellation":
        size = unit * 1.15
        row = 0
        y = 0
        while y < h + size:
            x = -size if row % 2 else 0
            while x < w + size:
                pts = [(x + size * math.cos(math.radians(a)), y + size * math.sin(math.radians(a)))
                       for a in range(0, 360, 60)]
                c.setStrokeColor(Color(1, 1, 1, alpha=.5))
                c.setFillColor(Color(1, 1, 1, alpha=.12 if row % 2 else .28))
                _polygon(c, pts, fill=True)
                x += size * 2
            row += 1
            y += size * 1.72
    elif pattern == "chevron":
        step = unit * 1.3
        c.setStrokeColor(Color(1, 1, 1, alpha=.48))
        c.setLineWidth(_mm(1.1))
        for y in range(-int(step), int(h + step), int(step)):
            for x in range(-int(step), int(w + step), int(step)):
                c.line(x, y, x + step * .5, y + step * .45)
                c.line(x + step * .5, y + step * .45, x + step, y)
                c.line(x + step * .5, y + step * .45, x + step, y + step)
    elif pattern == "guilloche":
        step = unit * .52
        c.setStrokeColor(Color(1, 1, 1, alpha=.35))
        c.setLineWidth(_mm(.32))
        for offset in range(0, int(h + step), int(step)):
            path = c.beginPath()
            for index in range(161):
                x = w * index / 160
                y = offset + math.sin(index * .19 + offset * .03) * step * .9
                if index == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            c.drawPath(path, stroke=1, fill=0)
    elif pattern == "millefleur":
        step = unit * .95
        c.setStrokeColor(Color(1, 1, 1, alpha=.65))
        for row, y in enumerate(range(0, int(h + step), int(step))):
            for col, x in enumerate(range(0, int(w + step), int(step))):
                _flower(c, x + (row % 2) * step * .4, y, step * (.22 + (col % 3) * .035))
                _leaf(c, x + step * .28, y - step * .15, step * .36, 35 + (col % 2) * 35)
    elif pattern == "chinoiserie":
        tile = unit * 4
        c.setStrokeColor(Color(1, 1, 1, alpha=.56))
        for y in range(0, int(h + tile), int(tile)):
            for x in range(0, int(w + tile), int(tile)):
                c.line(x, y + tile * .22, x + tile, y + tile * .22)
                c.arc(x + tile*.08, y + tile*.12, x + tile*.52, y + tile*.48, 0, 180)
                c.arc(x + tile*.42, y + tile*.12, x + tile*.94, y + tile*.48, 0, 180)
                c.line(x + tile*.18, y + tile*.22, x + tile*.18, y + tile*.58)
                c.line(x + tile*.82, y + tile*.22, x + tile*.82, y + tile*.58)
                _flower(c, x + tile*.32, y + tile*.66, tile*.14)
                _flower(c, x + tile*.68, y + tile*.72, tile*.11)
    elif pattern in ("foliage", "arts_crafts"):
        tile = unit * (2.8 if pattern == "foliage" else 3.8)
        c.setStrokeColor(Color(1, 1, 1, alpha=.55))
        for row, y in enumerate(range(0, int(h + tile), int(tile))):
            for x in range(0, int(w + tile), int(tile)):
                path = c.beginPath()
                if pattern == "foliage":
                    path.moveTo(x, y)
                    path.curveTo(x + tile*.2, y + tile*.2, x - tile*.1, y + tile*.55, x + tile*.35, y + tile)
                    c.drawPath(path, stroke=1, fill=0)
                    _leaf(c, x + tile*.08, y + tile*.22, tile*.38, 35)
                    _leaf(c, x + tile*.1, y + tile*.56, tile*.38, -30)
                    _leaf(c, x + tile*.24, y + tile*.76, tile*.32, 32)
                else:
                    path.moveTo(x, y + tile*.5)
                    path.curveTo(x + tile*.35, y + tile*1.1, x + tile*.65, y - tile*.1, x + tile, y + tile*.5)
                    c.drawPath(path, stroke=1, fill=0)
                    for factor in (.22, .5, .78):
                        _leaf(c, x + tile*factor, y + tile*.5, tile*.35, 38)
                        _leaf(c, x + tile*factor, y + tile*.5, tile*.35, 142)
                    _flower(c, x + tile*.5, y + tile*.5, tile*.16)
    elif pattern == "marbled":
        step = unit * .42
        c.setStrokeColor(Color(1, 1, 1, alpha=.4))
        c.setLineWidth(_mm(.35))
        for line in range(-2, int(h / step) + 3):
            path = c.beginPath()
            for i in range(161):
                x = w * i / 160
                y = line * step + math.sin(i * .11 + line * .7) * step * 1.4 + math.sin(i * .037) * step
                if i == 0:
                    path.moveTo(x, y)
                else:
                    path.lineTo(x, y)
            c.drawPath(path, stroke=1, fill=0)
    elif pattern == "damask":
        tile = unit * 3.2
        c.setStrokeColor(Color(1, 1, 1, alpha=.58))
        for row, y in enumerate(range(0, int(h + tile), int(tile))):
            for x in range(0, int(w + tile), int(tile)):
                xx = x + (row % 2) * tile * .5
                _flower(c, xx + tile*.5, y + tile*.5, tile*.2)
                _leaf(c, xx + tile*.5, y + tile*.5, tile*.48, 45)
                _leaf(c, xx + tile*.5, y + tile*.5, tile*.48, 135)
                _leaf(c, xx + tile*.5, y + tile*.5, tile*.48, 225)
                _leaf(c, xx + tile*.5, y + tile*.5, tile*.48, 315)
    elif pattern == "art_nouveau":
        tile = unit * 3.7
        c.setStrokeColor(Color(1, 1, 1, alpha=.58))
        for x in range(0, int(w + tile), int(tile)):
            path = c.beginPath()
            path.moveTo(x + tile*.5, 0)
            path.curveTo(x - tile*.25, h*.3, x + tile*1.25, h*.68, x + tile*.45, h)
            c.drawPath(path, stroke=1, fill=0)
            for fraction in (.2, .42, .64, .84):
                y = h * fraction
                _leaf(c, x + tile*.42, y, tile*.55, 35)
                _leaf(c, x + tile*.42, y, tile*.55, 145)
            _flower(c, x + tile*.48, h*.5, tile*.2)
    elif pattern == "art_deco":
        tile = unit * 4
        c.setStrokeColor(Color(1, 1, 1, alpha=.6))
        c.setLineWidth(_mm(.7))
        for x in range(0, int(w + tile), int(tile)):
            for ring in range(1, 7):
                inset = ring * tile * .11
                c.arc(x + inset, -tile*.15 + inset, x + tile - inset, tile*1.1 - inset, 20, 140)
            for ray in range(-2, 3):
                c.line(x + tile*.5, 0, x + tile*.5 + ray*tile*.18, h)
    elif pattern == "paisley":
        tile = unit * 3.2
        c.setStrokeColor(Color(1, 1, 1, alpha=.56))
        for row, y in enumerate(range(0, int(h + tile), int(tile))):
            for x in range(0, int(w + tile), int(tile)):
                xx = x + (row % 2) * tile*.5
                c.saveState()
                c.translate(xx + tile*.5, y + tile*.5)
                c.rotate(30 if row % 2 else -30)
                path = c.beginPath()
                path.moveTo(0, -tile*.42)
                path.curveTo(tile*.58, -tile*.12, tile*.34, tile*.48, -tile*.04, tile*.38)
                path.curveTo(-tile*.4, tile*.28, -tile*.28, -tile*.08, 0, -tile*.42)
                c.drawPath(path, stroke=1, fill=0)
                _flower(c, 0, 0, tile*.11)
                c.restoreState()


def _design_background(target: Path, width_mm: float, height_mm: float, color: str, pattern: str) -> Path:
    """Draw a selectable generated cover background."""
    w, h = _mm(width_mm), _mm(height_mm)
    c = canvas.Canvas(str(target), pagesize=(w, h))
    base = HexColor(color if color.startswith("#") else "#17324d")
    c.setFillColor(base)
    c.rect(0, 0, w, h, stroke=0, fill=1)
    # A quiet tint keeps patterns visible without competing with the cover text.
    tint = Color(min(1, base.red + .16), min(1, base.green + .16), min(1, base.blue + .16), alpha=.45)
    c.setStrokeColor(tint)
    c.setFillColor(tint)
    spacing = _mm(9)
    if pattern == "diagonal":
        c.setLineWidth(_mm(1.2))
        x = -h
        while x < w + h:
            c.line(x, 0, x + h, h)
            x += spacing * 2
    elif pattern == "dots":
        radius = _mm(1.2)
        x = spacing / 2
        while x < w:
            y = spacing / 2
            while y < h:
                c.circle(x, y, radius, stroke=0, fill=1)
                y += spacing
            x += spacing
    elif pattern == "grid":
        c.setLineWidth(_mm(.35))
        x = 0
        while x < w:
            c.line(x, 0, x, h)
            x += spacing
        y = 0
        while y < h:
            c.line(0, y, w, y)
            y += spacing
    elif pattern == "striped":
        c.setLineWidth(_mm(2))
        y = 0
        while y < h:
            c.line(0, y, w, y)
            y += _mm(8)
    elif pattern == "squares":
        size = _mm(12)
        row, y = 0, 0
        while y < h:
            col, x = 0, 0
            while x < w:
                if (row + col) % 2 == 0:
                    c.rect(x, y, size, size, stroke=0, fill=1)
                col += 1
                x += size
            row += 1
            y += size
    elif pattern == "rugged":
        c.setLineWidth(_mm(1.6))
        row, y = 0, 0
        while y < h:
            x = -spacing
            while x < w:
                shift = (row % 4) * spacing / 5
                c.line(x + shift, y, x + spacing * .55 + shift, y + spacing * .3)
                c.line(x + spacing * .55 + shift, y + spacing * .3,
                       x + spacing + shift, y + spacing * .12)
                x += spacing * 1.35
            row += 1
            y += spacing * .65
    elif pattern in {"bauhaus", "swiss_grid", "tessellation", "chevron", "guilloche", "millefleur",
                     "chinoiserie", "foliage", "arts_crafts", "marbled", "damask", "art_nouveau",
                     "art_deco", "paisley"}:
        _rich_pattern(c, w, h, pattern)
    c.showPage()
    c.save()
    return target


def _cover_band(width_mm: float, height_mm: float) -> bytes:
    """Add a translucent reading panel so white cover details stay legible over photos."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(_mm(width_mm), _mm(height_mm)))
    c.setFillColor(Color(0, 0, 0, alpha=.52))
    c.rect(0, _mm(height_mm * .14), _mm(width_mm), _mm(height_mm * .76), stroke=0, fill=1)
    c.showPage()
    c.save()
    return buffer.getvalue()


def _cover_accent(width_mm: float, height_mm: float, color: str) -> bytes:
    """A thin journal-theme rule used on both generated and image covers."""
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(_mm(width_mm), _mm(height_mm)))
    c.setFillColor(HexColor(color))
    c.rect(0, 0, _mm(width_mm), _mm(3), stroke=0, fill=1)
    c.showPage()
    c.save()
    return buffer.getvalue()


def _luminance(colour: str) -> float:
    value = (colour or "").strip().lstrip("#")
    try:
        r, g, b = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return 0.0

    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def readable_text_colour(text: str, background: str | None) -> str:
    """Keep the chosen text colour unless it is hard to read on a plain background
    (contrast below 3:1); then use near-black or white, whichever reads better."""
    if not background:
        return text
    lt, lb = _luminance(text), _luminance(background)
    contrast = (max(lt, lb) + 0.05) / (min(lt, lb) + 0.05)
    if contrast >= 3:
        return text
    return "#1B1B1B" if lb > 0.4 else "#FFFFFF"


def _cover_text(journal: JournalSettings, issue: IssueSettings, layout, side: str, background: str | None = None):
    """Create a transparent, Unicode-capable text page using the existing Word renderer."""
    page = fm.Page(layout)
    _, height = PAPER_SIZES_MM[layout.page_size]
    colour_value = readable_text_colour(getattr(journal, "cover_title_color", "") or "#FFFFFF", background)
    colour_value = colour_value.strip().lstrip("#")
    try:
        white_text = RGBColor.from_string(colour_value.upper())
    except ValueError:
        white_text = RGBColor(255, 255, 255)
    align = WD_ALIGN_PARAGRAPH.CENTER
    if side == "front":
        template_alignment = {
            "left": WD_ALIGN_PARAGRAPH.LEFT,
            "center": WD_ALIGN_PARAGRAPH.CENTER,
            "right": WD_ALIGN_PARAGRAPH.RIGHT,
        }.get(getattr(journal, "cover_text_alignment", "center"), WD_ALIGN_PARAGRAPH.CENTER)
        logo_position = (getattr(journal, "cover_logo_position", "top_right")
                         if issue.cover.logo_position == "top_right" else issue.cover.logo_position)
        title_position = getattr(journal, "cover_title_position", "center")
        title_font = getattr(journal, "cover_title_font", "") or layout.heading_font
        values = {
            "journal_name": journal.title,
            "issue_name": issue.title,
            "volume": f"{_lbl('volume', journal, issue)} {issue.volume}",
            "issue_number": f"{_lbl('issue', journal, issue)} {issue.number}",
            "month": issue.month,
            "year": str(issue.year),
            "publisher": journal.publisher,
            "website": journal.website,
            "email": journal.email,
            "print_issn": f"p-ISSN {journal.print_issn}" if journal.print_issn else "",
            "online_issn": f"e-ISSN {journal.e_issn}" if journal.e_issn else "",
            "tagline": journal.cover_tagline,
        }
        positions = issue.cover.detail_positions
        for position in ("top", "bottom"):
            keys = [key for key, value in values.items()
                    if value and positions.get(key, "top" if key == "tagline" else "hide") == position]
            if not keys:
                continue
            rows = []
            issue_keys = [key for key in ("volume", "issue_number", "month", "year") if key in keys]
            if issue.cover.issue_details_one_line and issue_keys:
                metadata_parts = []
                has_month_and_year = "month" in issue_keys and "year" in issue_keys
                for key in issue_keys:
                    if key == "year" and has_month_and_year:
                        continue
                    if key == "month" and has_month_and_year:
                        metadata_parts.append(f"{values['month']} {values['year']}")
                    else:
                        metadata_parts.append(values[key])
                metadata = "  •  ".join(metadata_parts)
                first_meta = min(keys.index(key) for key in issue_keys)
                rows.extend((key, values[key]) for key in keys[:first_meta])
                rows.append(("issue_metadata", metadata))
                rows.extend((key, values[key]) for key in keys[first_meta:] if key not in issue_keys)
            else:
                if "month" in keys and "year" in keys:
                    rows.append(("month_year", f"{values['month']} {values['year']}"))
                    keys.remove("month")
                    keys.remove("year")
                rows.extend((key, values[key]) for key in keys)
            first = True
            for key, text in rows:
                size = (layout.title_pt + 7 if key == "journal_name" else
                        layout.subtitle_pt + 2 if key == "issue_name" else layout.abstract_pt)
                if ((key == "journal_name" and issue.cover.journal_name_single_line)
                        or key == "issue_metadata"):
                    page_width, _ = PAPER_SIZES_MM[layout.page_size]
                    available_width = page_width - layout.margin_inside - layout.margin_outside
                    if position == "top" and logo_position in ("top_left", "top_right"):
                        available_width -= 28
                    size = max(6, min(size, available_width * 2.83465 / max(1, len(text) * .62)))
                paragraph = page.para(text, size=size,
                                      bold=key == "journal_name", italic=key == "issue_name",
                                      before=((height * ({"top": .06, "center": .28, "bottom": .48}.get(title_position, .28)
                                                         if position == "top" else .48)) * 2.83
                                              if first and position == "top" else
                                              (height * max(.05, .44 - {"top": .06, "center": .28, "bottom": .48}
                                                             .get(title_position, .28)) * 2.83
                                               if first else 0)),
                                      after=5, colour=white_text,
                                      font=title_font if key == "journal_name" else None,
                                      align=template_alignment if position == "top" else WD_ALIGN_PARAGRAPH.CENTER)
                if position == "top" and logo_position == "top_right":
                    paragraph.paragraph_format.right_indent = Mm(28)
                elif position == "top" and logo_position == "top_left":
                    paragraph.paragraph_format.left_indent = Mm(28)
                first = False
    else:
        page.para(journal.title, size=layout.title_pt + 7, bold=True,
                  before=height * .18 * 2.83, after=9, colour=white_text)
        if issue.title:
            page.para(issue.title, size=layout.subtitle_pt + 2, italic=True, after=8, colour=white_text)
        page.para(issue_line(journal, issue),
                  size=layout.body_pt + 1, after=5, colour=white_text)
        if journal.cover_tagline:
            page.para(journal.cover_tagline, size=layout.abstract_pt, italic=True, after=8,
                      colour=white_text)
        back_heading = _lbl("about_journal" if journal.back_cover_text else "aims_scope", journal, issue)
        back_text = journal.back_cover_text or journal.aims_scope
        if back_text:
            page.para(back_heading, size=layout.abstract_pt, bold=True,
                      before=5, after=2, colour=white_text, align=align)
            page.para(back_text, size=layout.abstract_pt - 1, after=5, colour=white_text, align=align)
        from ..settings.issn import issn_line

        issn = issn_line(journal)
        if issn:
            page.para(issn, size=layout.abstract_pt, before=4, colour=white_text, align=align)
        page.para(journal.publisher, size=layout.abstract_pt, before=8, colour=white_text, align=align)
        if journal.website:
            page.para(journal.website, size=layout.abstract_pt, colour=white_text, align=align)
        if journal.address:
            page.para(journal.address, size=layout.abstract_pt, colour=white_text, align=align)
        if journal.email:
            page.para(journal.email, size=layout.abstract_pt, colour=white_text, align=align)
    return page


def cover_pages(journal_folder: JournalFolder, issue_folder: IssueFolder, journal: JournalSettings,
                issue: IssueSettings) -> CoverPages:
    """Build image or designed covers, with issue details overlaid on both sides."""
    layout = issue.layout
    width, height = PAPER_SIZES_MM[layout.page_size]
    folder = issue_folder.work / "_cover"
    folder.mkdir(parents=True, exist_ok=True)

    def asset(name: str) -> Path | None:
        path = issue_folder.assets / name if name else None
        return path if path is not None and path.is_file() else None

    if getattr(journal, "cover_style", "legacy") in STYLES:
        # The journal logo (Journal screen); an old per-issue copy could be out of date.
        logo = journal_folder.logo_path(journal) or asset(issue.cover.logo_image)
        articles = issue_folder.load_articles(issue)
        front, back, notes = build_covers(journal.cover_style, journal, issue, articles, folder,
                                          asset(issue.cover.front_image), asset(issue.cover.back_image), logo)
        return CoverPages(front, back, folder / "front_base.pdf", folder / "back_base.pdf", notes,
                          journal_folder.logo_path(journal))

    front_color, back_color = cover_colors(journal, issue.cover)

    def plain(side: str) -> str | None:
        """The background colour, when the side has no picture."""
        image_name = getattr(issue.cover, f"{side}_image")
        if image_name and (issue_folder.assets / image_name).is_file():
            return None
        return front_color if side == "front" else back_color

    # Long texts are set smaller (up to three steps) before anything is cut.
    from dataclasses import replace as _replace

    notes = []
    text_pages: dict[str, Path] = {}
    for side in ("front", "back"):
        for step in range(4):
            scale = 1 - 0.12 * step
            small = _replace(layout, title_pt=layout.title_pt * scale, subtitle_pt=layout.subtitle_pt * scale,
                             body_pt=layout.body_pt * scale, abstract_pt=max(6.0, layout.abstract_pt * scale))
            rendered = fm.render({f"{side}_text": _cover_text(journal, issue, small, side, plain(side))},
                                 folder)[f"{side}_text"]
            with Pdf.open(rendered) as text_pdf:
                pages = len(text_pdf.pages)
            if pages == 1:
                break
        text_pages[f"{side}_text"] = rendered
        if pages > 1:
            notes.append(f"The {side} cover text is longer than one page even in smaller type and was cut; "
                         "shorten it in the journal details.")

    def build(side: str) -> Path:
        image_name = getattr(issue.cover, f"{side}_image")
        picture = issue_folder.assets / image_name if image_name else None
        if picture is not None and picture.is_file():
            background = image_page(picture, folder / f".{side}_background.pdf", width, height)
        else:
            background = _design_background(folder / f".{side}_background.pdf", width, height,
                                            front_color if side == "front" else back_color,
                                            getattr(issue.cover, f"{side}_pattern"))
        target = folder / f"{side}.pdf"
        _primary, accent, _pale = palette(journal)
        accent_layer = _cover_accent(width, height, accent)
        layers = [Layer(accent_layer)]
        if picture is not None and picture.is_file():
            # A reading band keeps the details legible over a photograph only.
            layers.append(Layer(_cover_band(width, height)))
        layers.append(Layer(text_pages[f"{side}_text"]))
        compose.overlay_page(background, layers, target)
        if side == "front" and issue.cover.logo_image:
            logo_position = (getattr(journal, "cover_logo_position", "top_right")
                             if issue.cover.logo_position == "top_right" else issue.cover.logo_position)
            add_logo(target, issue_folder.assets / issue.cover.logo_image, folder / ".front_logo.pdf",
                     _mm(width), _mm(height), logo_position,
                     getattr(journal, "cover_logo_offset_x_mm", 0),
                     getattr(journal, "cover_logo_offset_y_mm", 0))
            (folder / ".front_logo.pdf").replace(target)
        return target

    return CoverPages(build("front"), build("back"), notes=notes, logo=journal_folder.logo_path(journal))


def physical(issue: IssueSettings) -> PhysicalSettings:
    """Physical values; the sheet thickness comes from the paper's GSM and kind,
    and the cover card's thickness is added on both sides of the spine."""
    from .spine import cover_caliper_mm, paper_caliper_mm

    p = issue.printing
    thickness = paper_caliper_mm(p.paper_gsm, p.paper_type) if getattr(p, "paper_gsm", 0) else p.paper_thickness_mm
    cover = cover_caliper_mm(getattr(p, "cover_gsm", 0)) if getattr(p, "cover_gsm", 0) else 0.0
    return PhysicalSettings(paper_thickness_mm=thickness, glue_allowance_mm=round(p.glue_allowance_mm + 2 * cover, 3),
                            bleed_mm=p.bleed_mm, unprintable_edge_mm=p.unprintable_edge_mm,
                            min_spine_for_text_mm=p.min_spine_for_text_mm)


def journal_thickness(issue: IssueSettings, interior_pages: int) -> dict:
    """Book-block and spine figures for the screen: sheets, block mm, spine mm."""
    from .spine import sheet_count, spine_width_mm

    settings = physical(issue)
    measured = issue.printing.measured_stack_mm or None
    sheets = sheet_count(interior_pages)
    block = measured if measured else round(sheets * settings.paper_thickness_mm, 2)
    return {"sheets": sheets, "sheet_mm": settings.paper_thickness_mm, "block_mm": block,
            "spine_mm": spine_width_mm(interior_pages, settings.paper_thickness_mm, settings.glue_allowance_mm,
                                       measured)}


def spine_text(journal: JournalSettings, issue: IssueSettings) -> str:
    if issue.cover.spine_text.strip():
        return issue.cover.spine_text.strip()
    parts = []
    title_choice = getattr(journal, "spine_title", "full")
    if title_choice == "short":
        parts.append(journal.short_title or journal.title)
    elif title_choice != "none":
        parts.append(journal.title)
    number = []
    if getattr(journal, "spine_show_volume", True):
        if issue_language(issue) == "ml":
            number.append(f"{_lbl('volume', journal, issue)} {issue.volume}, "
                          f"{_lbl('issue', journal, issue)} {issue.number}")
        else:
            number.append(f"Vol. {issue.volume}, No. {issue.number}")
    if getattr(journal, "spine_show_year", True):
        number.append(str(issue.year))
    if number:
        parts.append(", ".join(number))
    return "   •   ".join(p for p in parts if p)


SPINE_STYLE_NAMES = {
    "match": "Same as the cover",
    "classic": "Classic: colour bands at the head and foot",
    "contemporary": "Contemporary: accent block at the head",
    "research": "Research: accent line along the edge",
    "minimal": "Minimal: white, dark text, nothing else",
    "heritage": "Heritage: double rules at the head and foot",
    "photo": "Full photograph: dark, accent foot",
}


def spine_style(journal: JournalSettings) -> str:
    """The spine design to use: its own choice, or the one matching the cover."""
    from .styles import STYLES

    chosen = getattr(journal, "spine_style", "match") or "match"
    if chosen in STYLES:
        return chosen
    cover = getattr(journal, "cover_style", "classic")
    return cover if cover in STYLES else "classic"


def spine_default_background(journal: JournalSettings) -> str:
    from ..settings.designs import palette

    primary, _accent, _pale = palette(journal)
    return {"minimal": "#FFFFFF", "photo": "#1B1B1B"}.get(spine_style(journal), primary)


def spine_colours(journal: JournalSettings) -> tuple[str, str]:
    from ..settings.designs import palette

    background = (getattr(journal, "spine_background", "") or spine_default_background(journal)).strip()
    default_text = palette(journal)[0] if spine_style(journal) == "minimal" else "#FFFFFF"
    text = (getattr(journal, "spine_text_color", "") or default_text).strip()
    return background, readable_text_colour(text, background)


def spine_margins(journal: JournalSettings, length_mm: float) -> tuple[float, float]:
    """Room (mm) kept free at the head and the foot of the spine for its decoration."""
    style = spine_style(journal)
    if style == "contemporary":
        return min(18.0, length_mm * 0.09) + 3, 8.0
    return 8.0, {"research": 14.0, "photo": 12.0}.get(style, 8.0)


def spine_shapes(journal: JournalSettings, thickness_mm: float, length_mm: float) -> list[tuple[str, float, float,
                                                                                               float, float]]:
    """The spine's decoration as (colour, x, y-from-the-head, width, height) in mm, for the PDF and the
    on-screen sketch alike."""
    from ..settings.designs import palette

    _primary, accent, _pale = palette(journal)
    t, L = thickness_mm, length_mm
    style = spine_style(journal)
    if style == "classic":
        return [(accent, 0, 6, t, 0.7), (accent, 0, L - 6.7, t, 0.7)]
    if style == "contemporary":
        return [(accent, 0, 0, t, min(18.0, L * 0.09))]
    if style == "research":
        edge = max(0.5, min(1.2, t * 0.12))
        return [(accent, 0, 0, edge, L), (accent, 0, L - 12, t, 12)]
    if style == "heritage":
        return [(accent, 0, 5, t, 0.35), (accent, 0, 6.2, t, 0.35),
                (accent, 0, L - 6.55, t, 0.35), (accent, 0, L - 5.35, t, 0.35)]
    if style == "photo":
        return [(accent, 0, L - 10, t, 10)]
    return []


def spine_pdf(journal: JournalSettings, issue: IssueSettings, length_mm: float, thickness_mm: float,
              folder: Path, logo: Path | None = None, text_allowed: bool = True) -> tuple[Path, list[str]]:
    """One page, thickness x length (mm): the spine with its colour, logo and text.

    The text is typeset by LibreOffice (any script, Malayalam included) on a
    long, thin page, shortened to fit, and turned to read from top to bottom.
    """
    from ..cover.styles import Line, TextBox, _box_document
    from ..tools import libreoffice

    notes: list[str] = []
    background, colour = spine_colours(journal)
    text = spine_text(journal, issue) if text_allowed else ""
    folder.mkdir(parents=True, exist_ok=True)
    logo_room = 0.0
    show_logo = bool(getattr(journal, "spine_show_logo", False) and logo is not None and Path(logo).is_file())
    if show_logo:
        from ..logo import for_place

        logo = for_place(journal, "spine", Path(logo), background) or logo
    if show_logo:
        logo_room = min(thickness_mm * 0.8, 12) + 4
    head_mm, foot_mm = spine_margins(journal, length_mm)
    text_layer = None
    if text:
        size = min(10.0, thickness_mm * 2.83 * 0.55)
        box_length = max(10.0, length_mm - head_mm - foot_mm - logo_room)
        for attempt in range(4):
            box = TextBox("spine", 0, 0, box_length, thickness_mm,
                          [Line(text, size * (1 - 0.15 * attempt), bold=True, colour=colour, align="center",
                                font=issue.layout.heading_font, after=0)])
            source = _box_document(box, issue.layout.body_font, issue.layout.indic_font, folder / "spine_text.docx")
            # Centre the line vertically in the spine.
            from docx import Document
            doc = Document(str(source))
            section = doc.sections[0]
            section.top_margin = Mm(max(0.0, (thickness_mm - size * (1 - 0.15 * attempt) * 0.42) / 2))
            doc.save(str(source))
            done = libreoffice.convert([source], "pdf", folder)
            produced = done.get(source)
            if produced is None:
                notes.append("The spine text could not be typeset (LibreOffice).")
                break
            with Pdf.open(produced) as check:
                pages = len(check.pages)
            if pages == 1:
                text_layer = produced
                break
        if text_layer is None and text:
            notes.append("The spine text is too long for the spine even in smaller type; shorten it "
                         "(Design screen → Spine, or the issue's own spine text).")
    w, h = _mm(thickness_mm), _mm(length_mm)
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(w, h))
    c.setFillColor(HexColor(background))
    c.rect(0, 0, w, h, stroke=0, fill=1)
    for fill, x, y, sw, sh in spine_shapes(journal, thickness_mm, length_mm):
        c.setFillColor(HexColor(fill))
        c.rect(_mm(x), h - _mm(y + sh), _mm(sw), _mm(sh), stroke=0, fill=1)
    if show_logo:
        size = _mm(min(thickness_mm * 0.8, 12))
        try:
            c.drawImage(ImageReader(str(logo)), (w - size) / 2, h - _mm(head_mm) - size, size, size,
                        mask="auto", preserveAspectRatio=True)
        except Exception:
            pass
    c.showPage()
    c.save()
    base = Pdf.open(io.BytesIO(buffer.getvalue()))
    target = folder / "spine.pdf"
    if text_layer is not None:
        with Pdf.open(text_layer) as text_pdf:
            form = base.copy_foreign(text_pdf.pages[0].as_form_xobject())
            page = base.pages[0]
            name = page.add_resource(form, Name.XObject, prefix="Spine")
            # Turned a quarter clockwise: the line reads from the top down, as
            # on English-language books; it starts below the logo.
            top = h - _mm(head_mm + logo_room)
            content = (f"q 0 -1 1 0 0 {top:.3f} cm {name} Do Q").encode()
            page.contents_add(base.make_stream(content), prepend=False)
            base.save(target)
    else:
        base.save(target)
    base.close()
    return target, notes


def _marks_overlay(width: float, height: float, draw) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=(width, height))
    register_fonts()
    draw(c)
    c.showPage()
    c.save()
    return buffer.getvalue()


def staple_cover(covers: CoverPages, issue: IssueSettings, target: Path) -> list[str]:
    """Back cover left, front cover right, on one landscape sheet (A4 for A5, A3 for A4)."""
    width, height = PAPER_SIZES_MM[issue.layout.page_size]
    sheet_w, sheet_h, ox, oy = booklet_sheet_mm(issue.layout.page_size, PAPER_SIZES_MM,
                                                SHEET_FOR_BOOKLET.get(issue.layout.page_size))
    layers = [Layer(covers.back, rect=(_mm(ox), _mm(oy), _mm(ox + width), _mm(oy + height))),
              Layer(covers.front, rect=(_mm(ox + width), _mm(oy), _mm(ox + 2 * width), _mm(oy + height)))]
    edge = issue.printing.unprintable_edge_mm

    def marks(c):
        if not issue.printing.crop_marks:
            return
        # Short fold ticks at top and bottom, inside the printable area.
        c.setStrokeColor(Color(0.5, 0.5, 0.5))
        c.setLineWidth(0.4)
        x = _mm(ox + width)
        c.line(x, _mm(sheet_h - edge), x, _mm(sheet_h - edge - 4))
        c.line(x, _mm(edge), x, _mm(edge + 4))
        if ox or oy:
            # Trim marks at the corners of the cover when it does not fill the sheet.
            for cx in (ox, ox + 2 * width):
                for cy in (oy, oy + height):
                    dx = -1 if cx == ox else 1
                    dy = -1 if cy == oy else 1
                    c.line(_mm(cx), _mm(cy + dy * 2), _mm(cx), _mm(cy + dy * 7))
                    c.line(_mm(cx + dx * 2), _mm(cy), _mm(cx + dx * 7), _mm(cy))

    layers.append(Layer(_marks_overlay(_mm(sheet_w), _mm(sheet_h), marks)))
    compose.compose_sheet(_mm(sheet_w), _mm(sheet_h), layers, target)
    return ["Print the cover sheet at 100% (no 'fit to page'). The picture edges fall in the printer's "
            f"unprintable border ({edge:g} mm); trim or accept a thin white edge."]


COVER_SHEETS = {"A3": (420.0, 297.0), "SRA3": (450.0, 320.0), "13x19": (482.6, 330.2)}
COVER_SHEET_CHOICES = {"auto": "Automatic: A3, or SRA3 when it does not fit", "A3": "A3 (420 × 297 mm)",
                       "SRA3": "SRA3 (450 × 320 mm)", "13x19": "13 × 19 in (483 × 330 mm)",
                       "exact": "Exact cover size, with room for the marks"}
MARK_ROOM = 12.0   # mm around the wrap for crop marks and the information line


def cover_sheet(wrap: WrapSize, issue: IssueSettings) -> tuple[str, float, float] | None:
    """(name, width, height) of the landscape sheet for the complete cover, or None if it does not fit."""
    choice = getattr(issue.export, "cover_sheet", "auto") or "auto"
    need_w, need_h = wrap.width_mm + 2 * MARK_ROOM, wrap.height_mm + 2 * MARK_ROOM

    def fits(name: str) -> bool:
        w, h = COVER_SHEETS[name]
        return wrap.width_mm + 8 <= w and wrap.height_mm + 8 <= h

    if choice == "exact":
        return ("exact size", round(need_w, 1), round(need_h, 1))
    if choice in COVER_SHEETS:
        return (choice, *COVER_SHEETS[choice]) if fits(choice) else None
    for name in ("A3", "SRA3", "13x19"):
        if fits(name):
            return (name, *COVER_SHEETS[name])
    return ("exact size", round(need_w, 1), round(need_h, 1))


def _with_bleed(page: Path, base: Path | None, x: float, y: float, w: float, h: float,
                left: float, right: float, bleed: float) -> list[Layer]:
    """A cover page at its exact size at (x, y), with its colours carried on over the bleed.

    The page itself is never enlarged, so what is trimmed is what the preview shows. Below it lie
    copies (without the text) stretched sideways, upwards and downwards, and both ways for the
    corners, so every colour band and picture runs straight on past the trim line.
    """
    under = base if base is not None and Path(base).is_file() else page
    x0, x1, y0, y1 = _mm(x - left), _mm(x + w + right), _mm(y - bleed), _mm(y + h + bleed)
    return [Layer(under, rect=(x0, y0, x1, y1), stretch=True),
            Layer(under, rect=(x0, _mm(y), x1, _mm(y + h)), stretch=True),
            Layer(under, rect=(_mm(x), y0, _mm(x + w), y1), stretch=True),
            Layer(page, rect=(_mm(x), _mm(y), _mm(x + w), _mm(y + h)), stretch=True)]


def _crop_marks(c, left: float, bottom: float, width: float, height: float, bleed: float) -> None:
    """Crop marks at the four corners of the trimmed size (mm), outside the bleed."""
    for x, dx in ((left, -1), (left + width, 1)):
        for y, dy in ((bottom, -1), (bottom + height, 1)):
            c.line(_mm(x), _mm(y + dy * (bleed + 1)), _mm(x), _mm(y + dy * (bleed + 6)))
            c.line(_mm(x + dx * (bleed + 1)), _mm(y), _mm(x + dx * (bleed + 6)), _mm(y))


def _separate_sheet(width: float, height: float, issue: IssueSettings) -> tuple[float, float]:
    """The sheet for one cover page printed on its own: the chosen one (either way round), else exact."""
    choice = getattr(issue.export, "cover_sheet", "auto") or "auto"
    names = [choice] if choice in COVER_SHEETS else [] if choice == "exact" else ["A3"]
    for name in names:
        long, short = COVER_SHEETS[name]
        for w, h in ((short, long), (long, short)):
            if width + 2 * 7 <= w and height + 2 * 7 <= h:
                return w, h
    return width + 2 * MARK_ROOM, height + 2 * MARK_ROOM


def glue_cover(covers: CoverPages, journal: JournalSettings, issue: IssueSettings, interior_pages: int,
               folder: Path, name: str) -> tuple[list[Path], list[str], WrapSize]:
    """Flat wrap with spine for professional binding."""
    settings = physical(issue)
    measured = issue.printing.measured_stack_mm or None
    wrap = wrap_size(issue.layout.page_size, interior_pages, settings, trimmed=True, measured_stack_mm=measured)
    notes: list[str] = []
    page_w, page_h = wrap.page_width_mm, wrap.page_height_mm
    bleed, spine = wrap.bleed_mm, wrap.spine_mm
    if not wrap.spine_text_allowed:
        notes.append(f"Spine is {spine:g} mm, below {settings.min_spine_for_text_mm:g} mm: spine left blank.")
    spine_page = None
    work = folder / "_spine"
    if spine > 0:
        try:
            spine_page, spine_notes = spine_pdf(journal, issue, page_h, spine, work, covers.logo,
                                                wrap.spine_text_allowed)
            notes += spine_notes
        except Exception as problem:
            notes.append(f"The spine could not be made: {problem}")

    files: list[Path] = []
    sheet = cover_sheet(wrap, issue)

    def spine_layers(x: float, y: float) -> list[Layer]:
        if spine_page is None:
            return []
        return _with_bleed(spine_page, None, x, y, spine, page_h, 0, 0, bleed)

    if sheet is not None and getattr(issue.export, "complete_cover", True):
        sheet_name, sheet_w, sheet_h = sheet          # landscape
        if sheet_name != "A3":
            notes.append(f"Complete cover on {sheet_name} ({sheet_w:g} × {sheet_h:g} mm).")
        ox, oy = (sheet_w - wrap.width_mm) / 2, (sheet_h - wrap.height_mm) / 2  # wrap's lower-left corner
        back_x, y = ox + bleed, oy + bleed
        spine_x = back_x + page_w
        front_x = spine_x + spine
        layers = _with_bleed(covers.back, covers.back_base, back_x, y, page_w, page_h, bleed, 0, bleed)
        layers += _with_bleed(covers.front, covers.front_base, front_x, y, page_w, page_h, 0, bleed, bleed)
        layers += spine_layers(spine_x, y)

        def marks(c):
            c.setStrokeColor(black)
            c.setLineWidth(0.3)
            if spine_page is None:
                c.setFillColor(HexColor(spine_colours(journal)[0]))
                c.rect(_mm(spine_x), _mm(oy), _mm(spine), _mm(wrap.height_mm), stroke=0, fill=1)
            if issue.printing.crop_marks:
                _crop_marks(c, back_x, y, 2 * page_w + spine, page_h, bleed)
                # Fold marks for the spine, top and bottom.
                for x in (spine_x, front_x):
                    c.line(_mm(x), _mm(oy - 1), _mm(x), _mm(oy - 6))
                    c.line(_mm(x), _mm(oy + wrap.height_mm + 1), _mm(x), _mm(oy + wrap.height_mm + 6))
            c.setFillColor(black)
            c.setFont(SANS, 7)
            c.drawString(_mm(8), _mm(3), f"{_plain_name(name)}  |  wrap {wrap.width_mm:g} x {wrap.height_mm:g} mm incl. "
                                         f"{bleed:g} mm bleed  |  spine {spine:g} mm  |  {interior_pages} pages  |  print at 100%")

        layers.append(Layer(_marks_overlay(_mm(sheet_w), _mm(sheet_h), marks)))
        target = folder / f"{name}_cover_glue_{wrap.file_label()}.pdf"
        compose.compose_sheet(_mm(sheet_w), _mm(sheet_h), layers, target)
        files.append(target)
    else:
        if getattr(issue.export, "complete_cover", True):
            notes.append(f"The complete cover ({wrap.width_mm:g} × {wrap.height_mm:g} mm) does not fit on the chosen "
                         "sheet: front and back covers and a spine strip are given as separate pages. Choose a "
                         "larger sheet (SRA3, 13 × 19 in, or the exact size) on the Cover and print screen.")
        # Front, back and spine strip, each on its own page with bleed and trim marks.
        parts = []
        for label, page, base, w in (("front", covers.front, covers.front_base, page_w),
                                     ("back", covers.back, covers.back_base, page_w),
                                     ("spine", spine_page, None, spine)):
            if page is None:
                continue
            sheet_w, sheet_h = _separate_sheet(w + 2 * bleed, page_h + 2 * bleed, issue)
            x, y = (sheet_w - w) / 2, (sheet_h - page_h) / 2

            def marks(c, x=x, y=y, w=w):
                if issue.printing.crop_marks:
                    c.setStrokeColor(black)
                    c.setLineWidth(0.3)
                    _crop_marks(c, x, y, w, page_h, bleed)

            part = folder / f".{name}_{label}.pdf"
            compose.compose_sheet(_mm(sheet_w), _mm(sheet_h),
                                  _with_bleed(page, base, x, y, w, page_h, bleed, bleed, bleed)
                                  + [Layer(_marks_overlay(_mm(sheet_w), _mm(sheet_h), marks))], part)
            parts.append(part)
        target = folder / f"{name}_cover_glue_separate_spine{spine:g}mm.pdf"
        merge.concatenate(parts, target)
        for part in parts:
            part.unlink(missing_ok=True)
        files.append(target)
    shutil.rmtree(work, ignore_errors=True)        # working files do not belong in the print folder
    return files, notes, wrap


def _plain_name(name: str) -> str:
    """The file name for the information line, which is set in a Latin font."""
    return name if printable(name) else "cover"
