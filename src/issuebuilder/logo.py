"""Prepare the journal logo for a place on the page.

* Own shape: a white (or near-white) background around the emblem is made
  see-through. Only the white that touches the picture's edges is removed, so
  white parts inside the emblem stay.
* Colour: the original colours, or one colour (black, white, red, yellow, any)
  for single-colour emblems; "auto" picks white on dark backgrounds and black
  on light ones. For a one-colour logo the drawing's darkness becomes its
  strength, so the white inside the lines turns see-through and the result is
  the drawing alone, never a solid blob.
* Outline: an optional thin contrast outline around the shape — white on dark
  backgrounds, black on light ones.

Prepared files are cached by their settings in the system's temporary folder.
"""

from __future__ import annotations

import hashlib
import tempfile
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

COLOURS = {"original": "Original colours", "auto": "Automatic (white on dark, black on light)",
           "#000000": "Black", "#FFFFFF": "White", "#C62828": "Red", "#F2C230": "Yellow"}
PLACES = {"front": "Front cover", "back": "Back cover", "spine": "Spine", "pages": "Inside pages"}
_FOLDER = Path(tempfile.gettempdir()) / "issuebuilder-logos"


def _luminance(colour: str) -> float:
    value = (colour or "#FFFFFF").lstrip("#")
    try:
        r, g, b = (int(value[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except (ValueError, IndexError):
        return 1.0
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_colour(background: str | None) -> str:
    """White on dark backgrounds, black on light ones (white paper if unknown)."""
    return "#FFFFFF" if background and _luminance(background) < 0.5 else "#000000"


def remove_background(image: Image.Image, tolerance: int = 40) -> Image.Image:
    """Make the near-white area connected to the picture's edges transparent."""
    rgba = image.convert("RGBA")
    width, height = rgba.size
    if width < 3 or height < 3:
        return rgba
    alpha = rgba.getchannel("A")
    if alpha.getextrema()[0] < 250:
        # Already has see-through parts: the uploader cut it out; keep it.
        return rgba
    # Flood-fill a marker colour from every edge pixel that is near white.
    work = rgba.convert("RGB")
    marker = (1, 254, 3)
    for x, y in [(x, 0) for x in range(0, width, 4)] + [(x, height - 1) for x in range(0, width, 4)] + \
                [(0, y) for y in range(0, height, 4)] + [(width - 1, y) for y in range(0, height, 4)]:
        r, g, b = work.getpixel((x, y))
        if min(r, g, b) >= 255 - tolerance and (r, g, b) != marker:
            ImageDraw.floodfill(work, (x, y), marker, thresh=tolerance)
    mask = Image.eval(ImageChops.difference(work, Image.new("RGB", work.size, marker)).convert("L"),
                      lambda v: 0 if v < 8 else 255)
    # Soften the cut edge by a hair so it does not look jagged.
    mask = mask.filter(ImageFilter.GaussianBlur(0.6))
    rgba.putalpha(ImageChops.multiply(alpha, mask))
    return rgba


def recolour(image: Image.Image, colour: str) -> Image.Image:
    """One colour: the drawing's darkness (and opacity) becomes the colour's strength."""
    rgba = image.convert("RGBA")
    grey = rgba.convert("L")
    ink = Image.eval(grey, lambda v: 255 - v)                  # dark lines → strong
    # Stretch so the darkest line is fully opaque.
    low, high = ink.getextrema()
    if high > 0:
        # Stretch, then lift the middle tones so thin lines keep their full colour.
        ink = Image.eval(ink, lambda v: min(255, int(255 * (min(1.0, v / high) ** 0.55))))
    strength = ImageChops.multiply(ink, rgba.getchannel("A"))
    value = colour.lstrip("#")
    rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    out = Image.new("RGBA", rgba.size, rgb + (0,))
    out.putalpha(strength)
    return out


def add_outline(image: Image.Image, colour: str, width_px: int, silhouette: Image.Image | None = None) -> Image.Image:
    """A ring of `colour` around the emblem's outer shape, width_px wide, drawn
    behind it. `silhouette` is the emblem's whole shape (an "L" mask); without it
    the image's own opacity is used."""
    rgba = image.convert("RGBA")
    pad = width_px + 2
    canvas = Image.new("RGBA", (rgba.width + 2 * pad, rgba.height + 2 * pad), (0, 0, 0, 0))
    canvas.paste(rgba, (pad, pad), rgba)
    shape = Image.new("L", canvas.size, 0)
    shape.paste(silhouette if silhouette is not None else rgba.getchannel("A"), (pad, pad))
    shape = shape.point(lambda v: 255 if v > 40 else 0)
    grown = shape.filter(ImageFilter.MaxFilter(2 * width_px + 1)).filter(ImageFilter.GaussianBlur(0.7))
    grown = ImageChops.subtract(grown, shape)        # only outside the shape
    value = colour.lstrip("#")
    rgb = tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))
    ring = Image.new("RGBA", canvas.size, rgb + (0,))
    ring.putalpha(grown)
    ring.alpha_composite(canvas)
    return ring


def prepare(logo: Path | None, colour: str = "original", outline: bool = True,
            background: str | None = None, folder: Path | None = None) -> Path | None:
    """A PNG of the logo ready for one place; None when there is no logo."""
    if logo is None or not Path(logo).is_file():
        return None
    folder = folder or _FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    stat = Path(logo).stat()
    key = hashlib.sha1(f"{Path(logo).resolve()}|{stat.st_size}|{stat.st_mtime_ns}|{colour}|{outline}|"
                       f"{background}|v3".encode()).hexdigest()[:16]
    target = folder / f"logo_{key}.png"
    if target.is_file():
        return target
    image = Image.open(logo)
    image.load()
    # Large logos are reduced first: a cover logo is at most a few centimetres.
    image.thumbnail((1200, 1200))
    shaped = remove_background(image)
    silhouette = shaped.getchannel("A")
    if colour == "auto":
        colour = contrast_colour(background)
    if colour and colour.startswith("#") and len(colour) == 7:
        shaped = recolour(shaped, colour)
        fill = colour
    else:
        fill = None
    if outline:
        ring = contrast_colour(background)
        if fill is not None and fill.upper() == ring.upper():
            ring = "#FFFFFF" if ring.upper() == "#000000" else "#000000"
        width = max(2, round(max(shaped.size) / 120))
        shaped = add_outline(shaped, ring, width, silhouette)
    box = shaped.getbbox()
    if box:
        shaped = shaped.crop(box)
    shaped.save(target)
    return target


def for_place(journal, place: str, logo: Path | None, background: str | None) -> Path | None:
    """The logo prepared with the journal's settings for one place (front, back, spine, pages)."""
    colours = getattr(journal, "logo_colours", {}) or {}
    return prepare(logo, colours.get(place, "original"), bool(getattr(journal, "logo_outline", True)), background)
