"""Front and back matter pages (blueprint M7): title page, imprint, masthead,
contents, author index, aims and scope, notes for authors, offprint details,
and the generated covers used when no cover picture is uploaded.

Each page is written as a small Word document and turned into PDF by
LibreOffice, so any script the editor types (for example Malayalam) prints
correctly.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.shared import Mm, Pt, RGBColor

from ..settings.defaults import PAPER_SIZES_MM
from ..settings.models import Article, IssueSettings, JournalSettings, LayoutSettings, copyright_statement
from ..settings.designs import palette
from ..settings import labels as L
from ..settings.script_fonts import script_font, scripts_in
from ..tools import libreoffice
from .word_layout import set_run_font, set_style_font, setup_pages, text_width_mm

CENTER, LEFT, JUSTIFY = WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.JUSTIFY


@dataclass
class ContentsEntry:
    article_id: str
    kind: str          # article type, e.g. "Research article"
    title: str
    authors: str
    page: str          # printed start page


class Page:
    """Small helper so the page builders below read like a description."""

    def __init__(self, layout: LayoutSettings, journal: JournalSettings | None = None):
        self.layout = layout
        self.journal = journal
        self.primary = RGBColor.from_string(palette(journal)[0].lstrip("#")) if journal else None
        self.accent = RGBColor.from_string(palette(journal)[1].lstrip("#")) if journal else None
        self.doc = Document()
        setup_pages(self.doc, layout)
        set_style_font(self.doc.styles["Normal"], layout.body_font, layout.body_pt, layout.indic_font)
        fmt = self.doc.styles["Normal"].paragraph_format
        fmt.space_before = Pt(0)
        fmt.space_after = Pt(0)
        # The first paragraph exists already in a new document; reuse it.
        self._fresh = True

    def para(self, text: str = "", size: float | None = None, bold: bool = False, italic: bool = False,
             align=CENTER, before: float = 0, after: float = 0, font: str | None = None,
             colour: RGBColor | None = None):
        if self._fresh and self.doc.paragraphs:
            p = self.doc.paragraphs[0]
        else:
            p = self.doc.add_paragraph()
        self._fresh = False
        p.alignment = align
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(after)
        if text:
            self.run(p, text, size, bold, italic, font, colour)
        return p

    def run(self, p, text: str, size: float | None = None, bold: bool = False, italic: bool = False,
            font: str | None = None, colour: RGBColor | None = None):
        r = p.add_run(text)
        face = font or self.layout.body_font
        scripts = scripts_in(text)
        complex_font = script_font(sorted(scripts)[0], self.layout.indic_font, self.layout.script_fonts,
                                    headings=face == self.layout.heading_font) if scripts else None
        set_run_font(r, face, size or self.layout.body_pt, self.layout.indic_font, complex_font)
        r.font.bold = bold
        r.font.italic = italic
        if scripts and (bold or italic):
            # Malayalam (complex script) text has its own bold and italic switches.
            from docx.oxml import OxmlElement
            from docx.oxml.ns import qn

            rpr = r._element.get_or_add_rPr()
            for flag, tag in ((bold, "w:bCs"), (italic, "w:iCs")):
                if flag and rpr.find(qn(tag)) is None:
                    rpr.append(OxmlElement(tag))
        if colour is not None:
            r.font.color.rgb = colour
        return r

    def picture(self, path: Path, width_mm: float, before: float = 0, after: float = 6):
        p = self.para(align=CENTER, before=before, after=after)
        p.add_run().add_picture(str(path), width=Mm(width_mm))
        return p

    def page_break(self):
        p = self.para()
        p.add_run().add_break(WD_BREAK.PAGE)

    @property
    def text_width(self) -> float:
        return text_width_mm(self.layout)

    def save(self, path: Path) -> Path:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(str(path))
        return path


def _issn_line(journal: JournalSettings) -> str:
    from ..settings.issn import issn_line

    return issn_line(journal)


# --------------------------------------------------------------------------- pages

def title_page(journal: JournalSettings, issue: IssueSettings, layout: LayoutSettings, logo: Path | None) -> Page:
    page = Page(layout, journal)
    _, height = PAPER_SIZES_MM[layout.page_size]
    top = height * 0.12
    spacer = height * 0.25
    if logo:
        width = min(32, page.text_width / 3)
        try:
            from PIL import Image

            with Image.open(logo) as picture:
                logo_height = width * picture.height / max(1, picture.width)
        except Exception:
            logo_height = width
        page.picture(logo, width, before=top * 2.83 / 2)
        # The logo takes the room of the top gap; take the rest from the gap above the publisher,
        # so the title page always stays on one page.
        spacer = max(8.0, spacer - (logo_height - top / 2))
        top = 0
    page.para(journal.title, size=layout.title_pt + 5, bold=True, before=top * 2.83, after=10,
              colour=page.primary)
    if issue.title:
        page.para(issue.title, size=layout.subtitle_pt + 1, italic=True, after=10)
    if journal.cover_tagline:
        page.para(journal.cover_tagline, size=layout.abstract_pt, italic=True, after=8,
                  colour=page.accent)
    page.para(L.issue_line(journal, issue), size=layout.body_pt + 1, before=18, after=4)
    page.para(_issn_line(journal), size=layout.abstract_pt, after=4)
    page.para(journal.publisher, size=layout.body_pt, bold=True, before=spacer * 2.83)
    if journal.address:
        page.para(journal.address, size=layout.abstract_pt)
    if journal.website:
        page.para(journal.website, size=layout.abstract_pt)
    return page


def imprint_page(journal: JournalSettings, issue: IssueSettings, layout: LayoutSettings) -> Page:
    """Copyright and imprint (verso of the title page)."""
    page = Page(layout, journal)
    small = layout.abstract_pt
    page.para(journal.title, size=layout.body_pt, bold=True, align=LEFT, after=2, colour=page.primary)
    page.para(f"{journal.frequency} journal  •  {L.issue_line(journal, issue)}", size=small, align=LEFT, after=2)
    page.para(_issn_line(journal), size=small, align=LEFT, after=10)
    for heading, text in (
        (L.label("publisher", journal, issue), "\n".join(x for x in (journal.publisher, journal.address) if x)),
        (L.label("contact", journal, issue), "\n".join(x for x in (journal.website, journal.email) if x)),
        (L.label("peer_review", journal, issue), journal.peer_review),
        (L.label("copyright", journal, issue), copyright_statement(journal)),
        (L.label("licence", journal, issue), journal.licence),
    ):
        if not text:
            continue
        page.para(heading, size=small, bold=True, align=LEFT, before=6, colour=page.accent)
        for line in text.split("\n"):
            page.para(line, size=small, align=LEFT)
    if journal.doi_prefix:
        page.para("DOI prefix", size=small, bold=True, align=LEFT, before=6)
        page.para(journal.doi_prefix, size=small, align=LEFT)
    page.para("The views expressed in the articles are those of the authors.",
              size=small - 1, italic=True, align=LEFT, before=14)
    return page


def masthead_page(journal: JournalSettings, layout: LayoutSettings, issue: IssueSettings | None = None) -> Page:
    page = Page(layout, journal)
    page.para(journal.title, size=layout.body_pt, bold=True, after=3, colour=page.primary)
    if journal.print_issn or journal.e_issn:
        page.para(_issn_line(journal), size=layout.abstract_pt, after=2)
    if journal.website:
        page.para(journal.website, size=layout.abstract_pt, after=8)
    page.para(L.label("editorial_board", journal, issue), size=layout.h1_pt + 1, bold=True,
              font=layout.heading_font, after=12, colour=page.primary)
    if journal.editor_in_chief:
        page.para(L.label("editor_in_chief", journal, issue), size=layout.abstract_pt, bold=True, before=4)
        page.para(journal.editor_in_chief, size=layout.body_pt)
    if journal.editors:
        page.para(L.label("editors", journal, issue), size=layout.abstract_pt, bold=True, before=10)
        for name in journal.editors:
            page.para(name, size=layout.body_pt)
    if journal.board:
        # The page heading already says "Editorial Board": the list is headed "Members" (only when
        # an Editor-in-Chief or editors come first; otherwise no second heading is needed).
        if journal.editor_in_chief or journal.editors:
            page.para(L.label("members", journal, issue), size=layout.abstract_pt, bold=True, before=10, after=4)
        for member in journal.board:
            p = page.para(align=CENTER, after=3)
            page.run(p, member.name, layout.body_pt)
            detail = ", ".join(x for x in (member.role, member.institution) if x)
            if detail:
                p.add_run().add_break()
                page.run(p, detail, layout.abstract_pt, italic=True)
    return page


def contents_page(journal: JournalSettings, issue: IssueSettings, layout: LayoutSettings,
                  entries: list[ContentsEntry]) -> Page:
    page = Page(layout, journal)
    page.para(L.label("contents", journal, issue), size=layout.h1_pt + 2, bold=True,
              font=layout.heading_font, after=4, colour=page.primary)
    page.para(L.issue_line(journal, issue), size=layout.abstract_pt, after=12)
    tab_at = Mm(page.text_width)
    style = getattr(layout, "contents_style", "dots") or "dots"
    kinds = {e.kind for e in entries}
    previous_kind = None
    for entry in entries:
        if len(kinds) > 1 and entry.kind != previous_kind:
            page.para(_plural(entry.kind).upper(), size=layout.abstract_pt - 0.5, bold=True,
                      font=layout.heading_font, align=LEFT, before=8, after=3, colour=page.accent)
            previous_kind = entry.kind
        _contents_entry(page, layout, entry, style, tab_at)
    return page


CONTENTS_STYLES = {
    "dots": "Title, dots, page number at the right",
    "right": "Title, page number at the right (no dots)",
    "number_first": "Page number first, then the title",
    "line": "Title, thin line, page number",
    "dash": "Title – page number",
}


def _contents_entry(page: "Page", layout: LayoutSettings, entry: ContentsEntry, style: str, tab_at) -> None:
    size = layout.abstract_pt + 0.5
    p = page.para(align=LEFT, before=5)
    p.paragraph_format.right_indent = Mm(0)
    p.paragraph_format.keep_with_next = True
    tabs = p.paragraph_format.tab_stops
    author_indent = None
    if style == "number_first":
        tabs.add_tab_stop(Mm(12), WD_TAB_ALIGNMENT.LEFT)
        p.paragraph_format.left_indent = Mm(12)
        p.paragraph_format.first_line_indent = Mm(-12)
        page.run(p, entry.page, size, bold=True)
        page.run(p, "\t" + entry.title, size)
        author_indent = Mm(12)
    elif style == "dash":
        page.run(p, entry.title, size)
        if entry.page:
            page.run(p, "  –  " + entry.page, size, bold=True)
    else:
        leader = {"dots": WD_TAB_LEADER.DOTS, "line": WD_TAB_LEADER.LINES}.get(style, WD_TAB_LEADER.SPACES)
        tabs.add_tab_stop(tab_at, WD_TAB_ALIGNMENT.RIGHT, leader)
        page.run(p, entry.title + "\t" + entry.page, size)
    if entry.authors:
        a = page.para(entry.authors, size=layout.abstract_pt - 0.5, italic=True, align=LEFT)
        if author_indent is not None:
            a.paragraph_format.left_indent = author_indent


def _plural(kind: str) -> str:
    if kind.endswith("y"):
        return kind[:-1] + "ies"
    return kind if kind.endswith("s") or kind == "Editorial" else kind + "s"


def author_index_page(layout: LayoutSettings, names: list[tuple[str, str]], heading: str = "Author Index") -> Page:
    page = Page(layout)
    page.para(heading, size=layout.h1_pt + 1, bold=True, font=layout.heading_font, after=10)
    tab_at = Mm(page.text_width)
    for name, pages in names:
        p = page.para(align=LEFT, after=1)
        p.paragraph_format.tab_stops.add_tab_stop(tab_at, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
        page.run(p, f"{name}\t{pages}", layout.abstract_pt)
    return page


def text_page(layout: LayoutSettings, heading: str, text: str) -> Page:
    page = Page(layout)
    page.para(heading, size=layout.h1_pt + 1, bold=True, font=layout.heading_font, after=10)
    for line in text.split("\n"):
        if line.strip():
            page.para(line.strip(), size=layout.body_pt, align=JUSTIFY, after=6)
    return page


def cover_matter_page(layout: LayoutSettings, text: str) -> Page:
    """Inside-cover notes or advertising supplied by the journal editor."""
    page = Page(layout)
    for line in text.splitlines():
        if line.strip():
            page.para(line.strip(), size=layout.body_pt, align=JUSTIFY, after=6)
    return page


def offprint_details_page(journal: JournalSettings, issue: IssueSettings, layout: LayoutSettings,
                          article: Article, pages: str, how_to_cite: str) -> Page:
    """Publication details for a single-article offprint (blueprint M12)."""
    page = Page(layout)
    small = layout.abstract_pt
    page.para("OFFPRINT", size=small, bold=True, font=layout.heading_font, after=8)
    page.para(journal.title, size=layout.body_pt + 1, bold=True, after=2)
    page.para(L.issue_line(journal, issue), size=small, after=2)
    page.para(_issn_line(journal), size=small, after=12)
    if journal.editor_in_chief:
        page.para(L.label("editor_in_chief", journal, issue), size=small, bold=True, after=1)
        page.para(journal.editor_in_chief, size=small - 1, after=3)
    if journal.editors:
        page.para(L.label("editors", journal, issue), size=small, bold=True, after=1)
        for editor in journal.editors:
            page.para(editor, size=small - 1, after=1)
    if journal.board:
        page.para(L.label("editorial_board", journal, issue), size=small, bold=True, before=2, after=3)
        for member in journal.board:
            detail = ", ".join(x for x in (member.role, member.institution) if x)
            page.para(member.name + (f" — {detail}" if detail else ""), size=small - 1, after=1)
        page.para("", size=small, after=4)
    page.para(article.title, size=layout.body_pt, bold=True, after=2)
    if article.author_names:
        page.para(article.author_names, size=small, italic=True, after=2)
    page.para(f"Pages {pages}", size=small, after=2)
    if article.doi:
        page.para(f"https://doi.org/{article.doi}", size=small, after=2)
    if how_to_cite:
        page.para("How to cite", size=small, bold=True, align=LEFT, before=10)
        page.para(how_to_cite, size=small, align=LEFT)
    page.para("Publisher", size=small, bold=True, align=LEFT, before=10)
    page.para(", ".join(x for x in (journal.publisher, journal.address) if x), size=small, align=LEFT)
    page.para(", ".join(x for x in (journal.website, journal.email) if x), size=small, align=LEFT)
    page.para("Copyright and licence", size=small, bold=True, align=LEFT, before=10)
    page.para(journal.copyright_text, size=small, align=LEFT)
    page.para(journal.licence, size=small, align=LEFT)
    return page


def generated_front_cover(journal: JournalSettings, issue: IssueSettings, layout: LayoutSettings,
                          logo: Path | None) -> Page:
    """Plain front cover used when no cover picture has been uploaded."""
    page = Page(layout, journal)
    _, height = PAPER_SIZES_MM[layout.page_size]
    page.para(_issn_line(journal), size=layout.abstract_pt - 1, after=0)
    page.para(journal.title, size=layout.title_pt + 9, bold=True, before=height * 0.18 * 2.83, after=10,
              colour=page.primary)
    if issue.title:
        page.para(issue.title, size=layout.subtitle_pt + 2, italic=True, after=6)
    if journal.cover_tagline:
        page.para(journal.cover_tagline, size=layout.abstract_pt, italic=True, after=8,
                  colour=page.accent)
    page.para(L.issue_line(journal, issue), size=layout.body_pt + 1, before=10)
    if logo:
        page.picture(logo, 28, before=height * 0.12 * 2.83)
    page.para(journal.publisher, size=layout.body_pt, bold=True, before=20)
    return page


def generated_back_cover(journal: JournalSettings, issue: IssueSettings, layout: LayoutSettings) -> Page:
    page = Page(layout, journal)
    page.para(journal.title, size=layout.h1_pt + 1, bold=True, after=10, before=20, colour=page.primary)
    if journal.back_cover_text:
        page.para(journal.back_cover_text, size=layout.abstract_pt, align=JUSTIFY, after=10,
                  colour=page.accent)
    if journal.aims_scope:
        page.para(L.label("aims_scope", journal, issue), size=layout.abstract_pt, bold=True, before=6, after=2)
        page.para(journal.aims_scope, size=layout.abstract_pt, align=JUSTIFY)
    page.para(_issn_line(journal), size=layout.abstract_pt, before=20)
    for line in (journal.publisher, journal.address, journal.website, journal.email):
        if line:
            page.para(line, size=layout.abstract_pt)
    return page


# --------------------------------------------------------------------------- rendering

def render(pages: dict[str, Page], folder: Path) -> dict[str, Path]:
    """Turn the pages into PDFs with one LibreOffice call. Returns {name: pdf}."""
    folder.mkdir(parents=True, exist_ok=True)
    sources = {name: page.save(folder / f"{name}.docx") for name, page in pages.items()}
    done = libreoffice.convert(list(sources.values()), "pdf", folder)
    missing = [name for name, src in sources.items() if src not in done]
    if missing:
        raise RuntimeError("LibreOffice could not make: " + ", ".join(missing))
    return {name: done[src] for name, src in sources.items()}


__all__ = ["ContentsEntry", "Page", "render", "title_page", "imprint_page", "masthead_page",
           "contents_page", "author_index_page", "text_page", "offprint_details_page",
           "generated_front_cover", "generated_back_cover", "WD_SECTION", "WD_TABLE_ALIGNMENT"]
