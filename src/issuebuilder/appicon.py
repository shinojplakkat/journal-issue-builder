"""The program icon: a Kerala lamp (nilavilakku) over an open book, navy and gold.

Drawn with Pillow so the build (installer icons) and the running program
(window icon) use the same picture."""

from pathlib import Path

from PIL import Image, ImageDraw

NAVY, GOLD, FLAME, WHITE, PAGE = (31, 58, 95), (214, 164, 55), (255, 196, 64), (255, 255, 255), (232, 232, 232)


def draw(size: int = 256) -> Image.Image:
    big = 1024                       # drawn large, then reduced: smooth edges
    s = big / 256
    image = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)

    def p(*points):
        return [(x * s, y * s) for x, y in points]

    d.rounded_rectangle([8 * s, 8 * s, 248 * s, 248 * s], radius=44 * s, fill=NAVY)
    # open book at the foot
    d.polygon(p((32, 176), (126, 190), (126, 226), (32, 212)), fill=WHITE)
    d.polygon(p((130, 190), (224, 176), (224, 212), (130, 226)), fill=PAGE)
    # the lamp: flame, oil plate, stem with a knot, base
    d.polygon(p((128, 26), (140, 50), (136, 64), (128, 70), (120, 64), (116, 50)), fill=FLAME)
    d.polygon(p((128, 40), (133, 54), (128, 64), (123, 54)), fill=WHITE)
    d.polygon(p((88, 76), (168, 76), (156, 90), (100, 90)), fill=GOLD)
    d.rectangle(p((122, 90), (134, 150)), fill=GOLD)
    d.ellipse(p((114, 108), (142, 124)), fill=GOLD)
    d.polygon(p((100, 150), (156, 150), (170, 172), (86, 172)), fill=GOLD)
    return image.resize((size, size), Image.LANCZOS)



def icon_file() -> Path:
    """A PNG of the icon in the temporary folder, for the program window."""
    import tempfile

    target = Path(tempfile.gettempdir()) / "journal-issue-builder-icon.png"
    if not target.is_file():
        draw().save(target)
    return target
