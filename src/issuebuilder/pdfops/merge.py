"""Joining pages from many PDFs into one, with blank pages where needed."""

from __future__ import annotations

from pathlib import Path

import pikepdf
from pikepdf import Pdf

from .pages import mm


class PageSource:
    """Keeps each source PDF open once while pages are copied from it."""

    def __init__(self):
        self._open: dict[Path, Pdf] = {}

    def page(self, path: Path, index: int) -> pikepdf.Page:
        if path not in self._open:
            self._open[path] = Pdf.open(path)
        return self._open[path].pages[index]

    def keep(self, pdf: Pdf) -> Pdf:
        """Keep another opened PDF alive until close()."""
        self._open[Path(f"<kept {len(self._open)}>")] = pdf
        return pdf

    def open(self, path: Path) -> Pdf:
        return self.keep(Pdf.open(path))

    def close(self) -> None:
        for pdf in self._open.values():
            pdf.close()
        self._open.clear()


def assemble(items: list[tuple[Path | None, int]], width_mm: float, height_mm: float) -> tuple[Pdf, PageSource]:
    """Make one PDF from (source, page index) pairs; a None source is a blank page.

    The caller must close the returned PageSource after saving the PDF,
    because pikepdf reads page content lazily from the open sources.
    """
    out = Pdf.new()
    sources = PageSource()
    for source, index in items:
        if source is None:
            out.add_blank_page(page_size=(mm(width_mm), mm(height_mm)))
        else:
            page = sources.page(source, index)
            box = [float(v) for v in page.mediabox]
            page_w, page_h = box[2] - box[0], box[3] - box[1]
            if page_w > page_h * 1.05 and height_mm > width_mm:
                _append_turned(out, page, mm(width_mm), mm(height_mm))
            else:
                out.pages.append(page)
    return out, sources


def _append_turned(out: Pdf, page, width: float, height: float) -> None:
    """A landscape page (a wide table) placed turned on a portrait page."""
    out.add_blank_page(page_size=(width, height))
    target = out.pages[-1]
    form = out.copy_foreign(page.as_form_xobject())
    name = target.add_resource(form, pikepdf.Name.XObject, prefix="Turned")
    box = [float(v) for v in page.mediabox]
    src_w, src_h = box[2] - box[0], box[3] - box[1]
    scale = min(width / src_h, height / src_w, 1.0)
    # Turn 90 degrees anticlockwise: the table's top faces the left edge.
    x_off = (width - src_h * scale) / 2 + src_h * scale
    y_off = (height - src_w * scale) / 2
    content = (f"q 0 {scale:.5f} {-scale:.5f} 0 {x_off:.3f} {y_off:.3f} cm "
               f"1 0 0 1 {-box[0]:.3f} {-box[1]:.3f} cm {name} Do Q").encode()
    target.obj.Contents = out.make_stream(content)


def add_cover_pages(pdf: Pdf, sources: PageSource, front: Path | None, back: Path | None) -> None:
    """Add optional front and back cover pages to an assembled issue PDF."""
    if front is not None:
        pdf.pages.insert(0, sources.open(front).pages[0])
    if back is not None:
        pdf.pages.append(sources.open(back).pages[0])


def save(pdf: Pdf, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(target)


def concatenate(files: list[Path], target: Path) -> None:
    out = Pdf.new()
    opened = [Pdf.open(f) for f in files]
    try:
        for pdf in opened:
            out.pages.extend(pdf.pages)
        out.save(target)
    finally:
        for pdf in opened:
            pdf.close()
