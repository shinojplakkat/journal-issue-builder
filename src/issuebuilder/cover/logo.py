"""Helpers for placing a project logo on a generated cover page."""
from __future__ import annotations

import io
from pathlib import Path

from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from ..pdfops.compose import Layer, overlay_page

TOP_LOGO_MAX_HEIGHT = 0.08
TOP_LOGO_TOP_INSET = 0.025


def add_logo(page: Path, logo: Path, target: Path, width_pt: float, height_pt: float,
             position: str, offset_x_mm: float = 0, offset_y_mm: float = 0) -> Path:
    """Overlay a proportionally scaled logo and return the resulting PDF path."""
    if not logo.is_file():
        return page
    reader = ImageReader(str(logo))
    image_w, image_h = reader.getSize()
    if position == "watermark":
        max_w, max_h = width_pt * .42, height_pt * .42
    elif position in ("top_left", "top_right"):
        # The cover's top colour band ends at 14% of the page height. Keep a
        # generous gap below the logo so it cannot spill onto the next band.
        max_w, max_h = width_pt * .16, height_pt * TOP_LOGO_MAX_HEIGHT
    else:
        max_w, max_h = width_pt * .24, height_pt * .16
    scale = min(max_w / image_w, max_h / image_h)
    draw_w, draw_h = image_w * scale, image_h * scale
    if position == "top_left":
        x, y = width_pt * .06, height_pt - draw_h - height_pt * TOP_LOGO_TOP_INSET
    elif position == "middle":
        x, y = (width_pt - draw_w) / 2, (height_pt - draw_h) / 2
    elif position == "watermark":
        x, y = (width_pt - draw_w) / 2, (height_pt - draw_h) / 2
    else:
        x, y = width_pt - draw_w - width_pt * .06, height_pt - draw_h - height_pt * TOP_LOGO_TOP_INSET
    # Fine placement is relative to the selected preset. Positive X moves right;
    # positive Y moves down, matching the editor's millimetre fields.
    x += float(offset_x_mm) * 72 / 25.4
    y -= float(offset_y_mm) * 72 / 25.4
    data = io.BytesIO()
    c = canvas.Canvas(data, pagesize=(width_pt, height_pt))
    if position == "watermark":
        c.saveState()
        c.setFillAlpha(.18)
        c.setStrokeAlpha(.18)
    c.drawImage(reader, x, y, draw_w, draw_h, mask="auto", preserveAspectRatio=True)
    if position == "watermark":
        c.restoreState()
    c.showPage()
    c.save()
    overlay_page(page, [Layer(data.getvalue())], target)
    return target
