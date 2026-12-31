"""Low-level PDF page composition used by covers and print outputs."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from pikepdf import Name, Pdf, Rectangle


@dataclass
class Layer:
    source: Path | bytes
    page: int = 0
    rect: tuple[float, float, float, float] | None = None
    shrink: bool = False
    expand: bool = False
    stretch: bool = False      # fill the rect exactly, even when the shape differs a little (bleed)


def _place_stretched(sheet: Pdf, page, source_page, rect: tuple[float, float, float, float], forms: dict,
                     key: tuple) -> None:
    """Draw source_page over the whole rect, stretched to its shape. Used again, the same page is
    not stored twice (forms keeps it by key)."""
    x0, y0, x1, y1 = (float(v) for v in source_page.mediabox)
    sx, sy = (rect[2] - rect[0]) / (x1 - x0), (rect[3] - rect[1]) / (y1 - y0)
    if key not in forms:
        forms[key] = page.add_resource(sheet.copy_foreign(source_page.as_form_xobject()), Name.XObject,
                                       prefix="Cover")
    content = f"q {sx:.6f} 0 0 {sy:.6f} {rect[0] - x0 * sx:.4f} {rect[1] - y0 * sy:.4f} cm {forms[key]} Do Q"
    page.contents_add(sheet.make_stream(content.encode()), prepend=False)


def _open(source: Path | bytes) -> Pdf:
    return Pdf.open(io.BytesIO(source)) if isinstance(source, bytes) else Pdf.open(source)


def overlay_page(source: Path, layers: list[Layer], target: Path) -> None:
    """Overlay one or more PDF layers onto the first page of a source PDF."""
    opened: list[Pdf] = []
    try:
        base = Pdf.open(source)
        opened.append(base)
        page = base.pages[0]
        for layer in layers:
            document = _open(layer.source)
            opened.append(document)
            if layer.rect is None:
                page.add_overlay(document.pages[layer.page])
            else:
                page.add_overlay(document.pages[layer.page], Rectangle(*layer.rect),
                                 shrink=layer.shrink, expand=layer.expand)
        target.parent.mkdir(parents=True, exist_ok=True)
        base.save(target)
    finally:
        for pdf in opened:
            pdf.close()


def compose_sheet(width_pt: float, height_pt: float, layers: list[Layer], target: Path) -> None:
    """Place cover or booklet layers onto a single blank PDF sheet."""
    opened: list[Pdf] = []
    by_path: dict[Path, Pdf] = {}
    forms: dict[tuple, Name] = {}
    try:
        sheet = Pdf.new()
        sheet.add_blank_page(page_size=(width_pt, height_pt))
        page = sheet.pages[0]
        for layer in layers:
            key = Path(layer.source) if not isinstance(layer.source, bytes) else None
            source = by_path.get(key) if key else None
            if source is None:
                source = _open(layer.source)
                opened.append(source)
                if key:
                    by_path[key] = source
            if layer.stretch and layer.rect is not None:
                _place_stretched(sheet, page, source.pages[layer.page], layer.rect, forms,
                                 (key or id(source), layer.page))
            elif layer.rect is None:
                page.add_overlay(source.pages[layer.page])
            else:
                page.add_overlay(source.pages[layer.page], Rectangle(*layer.rect),
                                 shrink=layer.shrink, expand=layer.expand)
        target.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(target)
    finally:
        for pdf in opened:
            pdf.close()
