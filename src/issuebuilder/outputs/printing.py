"""Print files (blueprint M10): glue mode in page order, staple mode imposed.

Interior is shifted for the binding gutter and, when Ghostscript is present,
converted to grayscale.
"""

from __future__ import annotations

from pathlib import Path

from ..assembler.issue import Plan
from ..pdfops import grayscale, imposition, merge
from ..pdfops.pages import shift_pdf_for_gutter
from ..settings.defaults import PAPER_SIZES_MM, SHEET_FOR_BOOKLET
from ..settings.models import GLUE, STAPLE, IssueSettings, JournalSettings
from .interior import build_interior



def binding_mode(issue: IssueSettings) -> str:
    """Resolve an explicit layout booklet choice, or use the Cover and print setting.

    A booklet arrangement always means stapled printing. The sheet it is
    imposed on follows the page size (A5 on A4, A4 on A3 ...), so a booklet
    choice made for another page size never stops the export.
    """
    if issue.layout.print_arrangement in ("booklet_a4", "booklet_a3"):
        return STAPLE
    return issue.printing.binding_mode


def flip_edge_for(mode: str, printing, paper: str) -> str:
    """Which edge the printer must turn the sheet on: 'long' or 'short'.

    Pages in reading order stand upright (long edge). A folded booklet has two pages side by side
    on a sheet lying on its side (short edge). A choice saved for the paper on the Cover and print
    screen replaces this; files saved before 0.14.3 hold the old fixed values, which count as
    automatic.
    """
    chosen = (printing.paper_profiles.get(profile_key(printing, paper)) or {}).get("flip_edge", "auto")
    if chosen in ("long", "short") and not getattr(printing, "flip_choice", False):
        chosen = "auto"
    if chosen in ("long", "short"):
        return chosen
    return "long" if mode == GLUE else "short"


def profile_key(_printing, paper: str) -> str:
    """The paper profile's name: B5, 170 × 240 mm and 6 × 9 in share one profile."""
    return paper if paper in ("A5", "A4", "A3", "A2") else "other"


def print_interior(plan: Plan, journal: JournalSettings, issue: IssueSettings, folder: Path,
                   name: str, *, proof: bool) -> tuple[list[Path], list[str]]:
    """Make the interior print file for the issue's binding mode. Returns (files, notes)."""
    notes: list[str] = []
    printing, layout = issue.printing, issue.layout
    mode = binding_mode(issue)
    interior = build_interior(plan, journal, issue, plan.pages, proof=proof)
    pdf = interior.pdf
    total = len(pdf.pages)

    gutter = printing.gutter_glue_mm if mode == GLUE else printing.gutter_staple_mm
    if gutter:
        # Extra space on the binding side: recto content moves right, verso left.
        shift_pdf_for_gutter(pdf, gutter)

    folder.mkdir(parents=True, exist_ok=True)
    size = layout.page_size
    paper = size if mode == GLUE else SHEET_FOR_BOOKLET.get(size, "A4")
    profile = printing.paper_profiles.get(profile_key(printing, paper), {})
    duplex = profile.get("duplex", True)
    flip_edge = flip_edge_for(mode, printing, paper)
    color_mode = profile.get("color_mode", "grayscale" if printing.grayscale else "color")
    # The colour words in the notes are filled in once grayscale conversion has been tried.
    if mode == GLUE:
        target = folder / f"{name}_print_interior_glue_{size}_{total}pages.pdf"
        merge.save(pdf, target)
        notes.append(f"Glue mode: {total} pages in reading order on {paper}, "
                     f"{'duplex' if duplex else 'single-sided'} ({flip_edge}-edge flip), 100% scale; "
                     "{colour}, even count, " f"{gutter:g} mm gutter.")
    else:
        sheet_name = SHEET_FOR_BOOKLET.get(size, "A4")
        target = folder / f"{name}_print_interior_staple_{size}-booklet-on-{sheet_name}_{total}pages.pdf"
        imposed = imposition.impose_pdf(pdf, size, PAPER_SIZES_MM, sheet_name)
        try:
            merge.save(imposed, target)
        finally:
            imposed.close()
        notes.append(f"Staple mode: {total} pages imposed on {total // 4} {paper} sheets "
                     f"({total // 2} sides). Print {'duplex' if duplex else 'single-sided'} "
                     f"({flip_edge}-edge flip), at 100% scale; " "{colour}. "
                     "Fold the stack in the middle and staple on the fold.")
        if total > printing.stapled_page_warning:
            notes.append(f"Warning: {total} pages may be too thick for an ordinary stapler "
                         f"(limit set to {printing.stapled_page_warning}).")
    interior.close()

    colour = "colour"
    if color_mode == "grayscale":
        gray = target.with_name(target.stem + "_grayscale.pdf")
        ok, message = grayscale.convert(target, gray)
        if ok:
            target.unlink()
            gray.rename(target)
            colour = "grayscale"
        else:
            colour = "colour (grayscale was asked for, see the note below)"
            notes.append(message)
    notes[0] = notes[0].replace("{colour}", colour)
    return [target], notes
