"""Booklet imposition for saddle stitching (blueprint section 6.3).

This module only works out the page ORDER. Placing the pages on the
paper with PyMuPDF comes in milestone 7.
"""

from dataclasses import dataclass

from pikepdf import Pdf, Rectangle

from .pages import mm


@dataclass(frozen=True)
class SheetSide:
    left: int
    right: int


@dataclass(frozen=True)
class Sheet:
    """One folded sheet. Sheet 0 is the outermost one."""

    index: int
    front: SheetSide
    back: SheetSide


def booklet_sheets(page_count: int) -> list[Sheet]:
    """Return the sheets of a saddle-stitched booklet, outermost first.

    For N pages and sheet k:
        front: left = N - 2k      right = 1 + 2k
        back : left = 2 + 2k      right = N - 1 - 2k
    """
    if page_count <= 0 or page_count % 4 != 0:
        raise ValueError(
            f"A stapled booklet needs a page count that is a multiple of 4 (got {page_count}). "
            "Pad with blank pages first."
        )
    n = page_count
    return [
        Sheet(
            index=k,
            front=SheetSide(left=n - 2 * k, right=1 + 2 * k),
            back=SheetSide(left=2 + 2 * k, right=n - 1 - 2 * k),
        )
        for k in range(n // 4)
    ]


def print_sequence(page_count: int) -> list[int]:
    """Page numbers in the order they go onto the printed sides, two per side.

    For N = 8: [8, 1, 2, 7, 6, 3, 4, 5]
    """
    sequence = []
    for sheet in booklet_sheets(page_count):
        sequence += [sheet.front.left, sheet.front.right, sheet.back.left, sheet.back.right]
    return sequence


def booklet_sheet_mm(size: str, paper_sizes_mm: dict[str, tuple[float, float]],
                     sheet: str | None = None) -> tuple[float, float, float, float]:
    """Sheet width and height (landscape) and the offset of the page pair on it.

    A5 on A4 (and A4 on A3) fills the sheet exactly. Other trim sizes are
    centred on the larger sheet, to be trimmed after binding.
    """
    width, height = paper_sizes_mm[size]
    pair_w, pair_h = 2 * width, height
    if sheet and sheet in paper_sizes_mm:
        short, long = paper_sizes_mm[sheet]
        if long >= pair_w - 0.5 and short >= pair_h - 0.5:
            return long, short, (long - pair_w) / 2, (short - pair_h) / 2
    return pair_w, pair_h, 0.0, 0.0


def impose_pdf(interior: Pdf, size: str, paper_sizes_mm: dict[str, tuple[float, float]],
               sheet: str | None = None) -> Pdf:
    """Place reading-order pages onto landscape sheets for saddle stitching."""
    width, height = paper_sizes_mm[size]
    sheet_w, sheet_h, ox, oy = booklet_sheet_mm(size, paper_sizes_mm, sheet)
    left = Rectangle(mm(ox), mm(oy), mm(ox + width), mm(oy + height))
    right = Rectangle(mm(ox + width), mm(oy), mm(ox + 2 * width), mm(oy + height))
    out = Pdf.new()
    for sheet in booklet_sheets(len(interior.pages)):
        for side in (sheet.front, sheet.back):
            out.add_blank_page(page_size=(mm(sheet_w), mm(sheet_h)))
            page = out.pages[-1]
            page.add_overlay(interior.pages[side.left - 1], left)
            page.add_overlay(interior.pages[side.right - 1], right)
    return out
