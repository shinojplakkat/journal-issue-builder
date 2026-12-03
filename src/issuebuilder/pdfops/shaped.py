"""Running headers and citation lines in Malayalam (or any text the bundled
Latin fonts cannot draw).

ReportLab cannot shape Malayalam (conjuncts, vowel signs), so such lines are
typeset by LibreOffice instead: every line goes on its own small page of one
Word file, LibreOffice makes the PDF, each page is cropped to its text and laid
on the article page at the header's position. Results are cached for the
session, so one export calls LibreOffice once.
"""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

import pikepdf

_CACHE: dict[tuple, tuple[Path, int, tuple[float, float, float, float]]] = {}
_WORK = Path(tempfile.gettempdir()) / "issuebuilder-shaped"


@dataclass
class Deferred:
    """A line the overlay could not draw itself."""

    page: int
    text: str
    size: float
    italic: bool
    x: float          # left edge, or right edge when align == "right"
    y: float          # baseline
    align: str = "left"
    max_width: float = 0


def _key(item: Deferred, latin: str, indic: str) -> tuple:
    return (item.text, round(item.size, 2), item.italic, latin, indic)


def render(items: list[Deferred], latin_font: str = "Liberation Serif", indic_font: str = "Manjari") -> None:
    """Typeset every line not yet in the cache with one LibreOffice call."""
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Mm, Pt

    from ..builder.word_layout import set_run_font
    from ..tools.libreoffice import convert_one

    missing: list[tuple] = []
    wanted: dict[tuple, Deferred] = {}
    for item in items:
        key = _key(item, latin_font, indic_font)
        if key not in _CACHE and key not in wanted:
            wanted[key] = item
            missing.append(key)
    if not missing:
        return
    _WORK.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(dir=_WORK))
    doc = Document()
    section = doc.sections[0]
    section.orientation = WD_ORIENT.LANDSCAPE
    section.page_width, section.page_height = Mm(400), Mm(25)
    for side in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(section, side, Mm(3))
    body = doc.paragraphs[0] if doc.paragraphs else doc.add_paragraph()
    for n, key in enumerate(missing):
        item = wanted[key]
        para = body if n == 0 else doc.add_paragraph()
        para.paragraph_format.page_break_before = n > 0
        para.paragraph_format.space_before = Pt(0)
        para.paragraph_format.space_after = Pt(0)
        run = para.add_run(item.text)
        set_run_font(run, latin_font, item.size, indic_font)
        run.font.italic = item.italic
    source = work / "lines.docx"
    doc.save(source)
    pdf_path = convert_one(source, "pdf", work)
    import pdfplumber

    with pdfplumber.open(pdf_path) as plumber:
        boxes = []
        for page in plumber.pages:
            chars = page.chars
            if not chars:
                boxes.append(None)
                continue
            height = float(page.height)
            x0 = min(c["x0"] for c in chars)
            x1 = max(c["x1"] for c in chars)
            # Baseline of the line, in PDF coordinates (origin bottom left): the
            # text matrix's y, else the glyph box bottom raised by the descent.
            matrix = chars[0].get("matrix")
            baseline = float(matrix[5]) if matrix else height - chars[0]["bottom"] + _descent(chars[0])
            top = height - min(c["top"] for c in chars)
            bottom = height - max(c["bottom"] for c in chars)
            boxes.append((x0, bottom, x1, top, baseline))
    for index, key in enumerate(missing):
        if index < len(boxes) and boxes[index]:
            x0, bottom, x1, top, baseline = boxes[index]
            _CACHE[key] = (pdf_path, index, (x0, bottom, x1, top, baseline))


def _descent(char: dict) -> float:
    """pdfplumber boxes run from descent to ascent; estimate the descent part."""
    size = float(char.get("size") or 10)
    return 0.22 * size


def place(pdf: pikepdf.Pdf, items: list[Deferred], latin_font: str = "Liberation Serif",
          indic_font: str = "Manjari") -> list[pikepdf.Pdf]:
    """Lay the typeset lines on pdf's pages. Returns the opened PDFs to keep alive."""
    if not items:
        return []
    try:
        render(items, latin_font, indic_font)
    except Exception:
        return []        # LibreOffice missing or failed: the line is left out, as before
    opened: dict[Path, pikepdf.Pdf] = {}
    for item in items:
        cached = _CACHE.get(_key(item, latin_font, indic_font))
        if not cached or item.page >= len(pdf.pages):
            continue
        path, index, (x0, bottom, x1, top, baseline) = cached
        if path not in opened:
            opened[path] = pikepdf.open(path)
        source = opened[path]
        width, height = x1 - x0, top - bottom
        scale = 1.0
        if item.max_width and width > item.max_width:
            scale = item.max_width / width
        snippet = pikepdf.Pdf.new()
        snippet.pages.append(source.pages[index])
        snippet_page = snippet.pages[0]
        box = [x0 - 0.5, bottom - 0.5, x1 + 0.5, top + 0.5]
        snippet_page.obj.MediaBox = pikepdf.Array(box)
        snippet_page.obj.CropBox = pikepdf.Array(box)
        w, h = (width + 1) * scale, (height + 1) * scale
        left = item.x - w if item.align == "right" else item.x
        below = item.y - (baseline - bottom + 0.5) * scale
        pdf.pages[item.page].add_overlay(snippet_page, pikepdf.Rectangle(left, below, left + w, below + h))
        opened[Path(f"<snippet {len(opened)}>")] = snippet
    return list(opened.values())


def clear_cache() -> None:
    _CACHE.clear()
