"""The book's own pages before and after the chapters (title page, contents, preface, index ...).

They are Word pages made into PDF by LibreOffice, like the journal's front matter, so Malayalam and
Devanagari text is shaped correctly.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt

from ..builder import front_matter as fm
from ..settings.models import LayoutSettings
from .models import Book

LABELS = {
    "en": {"details": "Publication Details", "foreword": "Foreword", "preface": "Preface",
           "acknowledgements": "Acknowledgements", "introduction": "Introduction", "contents": "Contents",
           "contributors": "Contributors", "appendices": "Appendices", "glossary": "Glossary",
           "bibliography": "Bibliography", "index_note": "Index", "no": "No.", "title": "Chapter",
           "page": "Page", "isbn_print": "ISBN (Print)", "isbn_ebook": "ISBN (Digital)", "series": "Series",
           "price": "Price", "edited_by": "Edited by", "about_book": "About the book",
           "first_edition": "First edition", "rights": "All rights reserved."},
    "ml": {"details": "പ്രസിദ്ധീകരണവിവരങ്ങൾ", "foreword": "അവതാരിക", "preface": "മുഖവുര",
           "acknowledgements": "കൃതജ്ഞത", "introduction": "ആമുഖം", "contents": "ഉള്ളടക്കം",
           "contributors": "ലേഖകർ", "appendices": "അനുബന്ധങ്ങൾ", "glossary": "പദസൂചി",
           "bibliography": "ഗ്രന്ഥസൂചി", "index_note": "സൂചിക", "no": "ക്രമം", "title": "അധ്യായം",
           "page": "പേജ്", "isbn_print": "ISBN (അച്ചടി)", "isbn_ebook": "ISBN (ഡിജിറ്റൽ)", "series": "പരമ്പര",
           "price": "വില", "edited_by": "എഡിറ്റർ:", "about_book": "പുസ്തകത്തെക്കുറിച്ച്",
           "first_edition": "ഒന്നാം പതിപ്പ്", "rights": "എല്ലാ അവകാശങ്ങളും നിക്ഷിപ്തം."},
}
ROLES_ML = {"author": "ഗ്രന്ഥകർത്താവ്", "editor": "എഡിറ്റർ", "translator": "വിവർത്തനം", "foreword": "അവതാരിക"}
FRONT_TEXTS = ("foreword", "preface", "acknowledgements", "introduction")
BACK_TEXTS = ("appendices", "glossary", "bibliography", "index_note")
INDIC_FAMILY = re.compile(r"malayalam|manjari|rachana|meera|anjali|kartika|karthika|nirmala|chilanka|uroob|gayathri"
                          r"|keraleeyam|dyuthi|suruma|raghu|panmana|devanagari|mangal|sanskrit|kokila|aparajita|utsaah",
                          re.I)


def book_language(book: Book) -> str:
    """'ml' for a Malayalam book, else 'en': from the Language box, or the title's own letters."""
    text = (book.language or "").casefold()
    if "malayalam" in text or "മലയാളം" in text:
        return "ml"
    letters = [c for c in book.title if c.isalpha() or "\u0d00" <= c <= "\u0d7f"]
    if letters and sum("\u0d00" <= c <= "\u0d7f" for c in letters) / len(letters) > 0.5:
        return "ml"
    return "en"


def label(book: Book, key: str) -> str:
    return LABELS[book_language(book)][key]


def indic_font(book: Book) -> str:
    """The Malayalam/Devanagari font: the body font when it is one, else the bundled Manjari."""
    return book.body_font if INDIC_FAMILY.search(book.body_font or "") else "Manjari"


def book_layout(book: Book, verso: bool = False) -> LayoutSettings:
    """The book's page as journal layout settings. verso: the first page is a left-hand page."""
    inside, outside = book.margin_inside_mm, book.margin_outside_mm
    if verso:
        inside, outside = outside, inside
    return LayoutSettings(
        page_size=book.trim_size, body_font=book.body_font or "Liberation Serif",
        heading_font=book.heading_font or "Liberation Sans", indic_font=indic_font(book),
        body_pt=book.body_font_size, line_pt=book.line_spacing_pt, title_pt=book.title_font_size,
        subtitle_pt=book.body_font_size + 2, h1_pt=book.heading_font_size,
        margin_top=book.margin_top_mm, margin_bottom=book.margin_bottom_mm,
        margin_inside=inside, margin_outside=outside)


def lead_names(book: Book) -> tuple[list[str], bool]:
    """(names for the title page and cover, are they editors)."""
    def of(*roles):
        return [c.name.strip() for c in book.contributors if c.name.strip() and c.role.strip().casefold() in roles]

    editors, authors = of("editor", "എഡിറ്റർ"), of("author", "ഗ്രന്ഥകർത്താവ്", "")
    if book.book_type == "monograph" and authors:
        return authors, False
    return (editors, True) if editors else (authors, False)


def by_line(book: Book) -> str:
    names, editors = lead_names(book)
    text = ", ".join(names)
    return f"{label(book, 'edited_by')} {text}" if editors and text else text


# --------------------------------------------------------------------------- pages

def _heading(page: fm.Page, book: Book, text: str) -> None:
    page.para(text, size=book.heading_font_size, bold=True, font=book.heading_font, after=16)


def _paragraphs(page: fm.Page, book: Book, text: str, align=None, size: float | None = None) -> None:
    align = {"left": fm.LEFT, "center": fm.CENTER, "right": fm.WD_ALIGN_PARAGRAPH.RIGHT}.get(
        book.paragraph_alignment, fm.JUSTIFY) if align is None else align
    for line in text.replace("\r", "").split("\n"):
        paragraph = page.para(line.strip(), size=size, align=align,
                              after=max(book.paragraph_space_after_pt, 4 if line.strip() else 0))
        if size is None:
            paragraph.paragraph_format.line_spacing = Pt(book.line_spacing_pt)


def _title(book: Book, layout: LayoutSettings) -> fm.Page:
    from ..settings.defaults import PAPER_SIZES_MM

    height = PAPER_SIZES_MM[book.trim_size][1] * 2.83
    page = fm.Page(layout)
    page.para(book.title, size=book.title_font_size, bold=True, font=book.heading_font, before=height * 0.16, after=10)
    if book.subtitle:
        page.para(book.subtitle, size=book.body_font_size + 2, after=14)
    if by_line(book):
        page.para(by_line(book), size=book.body_font_size + 2, before=height * 0.05)
    foot = [x for x in (book.publisher, book.publication_place, str(book.publication_year or "")) if x]
    for n, line in enumerate(foot):
        page.para(line, bold=n == 0, before=height * 0.14 if n == 0 else 2)
    return page


def _details(book: Book, layout: LayoutSettings) -> fm.Page:
    words = LABELS[book_language(book)]
    page = fm.Page(layout)
    _heading(page, book, words["details"])
    edition = words["first_edition"] if book.edition.strip() == LABELS["en"]["first_edition"] else book.edition
    rights = words["rights"] if book.copyright_statement.strip() == LABELS["en"]["rights"] else book.copyright_statement
    series = " ".join(x for x in (book.series_title, book.series_number) if x)
    lines = [book.title + (f": {book.subtitle}" if book.subtitle else ""), by_line(book),
             f"{edition}, {book.publication_year}" if edition else str(book.publication_year),
             f"{words['series']}: {series}" if series else "",
             f"{words['isbn_print']}: {book.isbn_print}" if book.isbn_print else "",
             f"{words['isbn_ebook']}: {book.isbn_ebook}" if book.isbn_ebook else "",
             f"© {book.copyright_year} {book.copyright_holder}" if book.copyright_holder else "",
             rights, book.publisher, book.publisher_address,
             f"{words['price']}: {book.price}" if book.price else ""]
    for line in lines:
        if line:
            page.para(line, size=max(8, book.body_font_size - 2), align=fm.LEFT, after=5)
    return page


def _centred_text(book: Book, layout: LayoutSettings, text: str) -> fm.Page:
    from ..settings.defaults import PAPER_SIZES_MM

    page = fm.Page(layout)
    page.para(before=PAPER_SIZES_MM[book.trim_size][1] * 2.83 * 0.22)
    _paragraphs(page, book, text, align=fm.CENTER)
    return page


def _text(book: Book, layout: LayoutSettings, heading: str, text: str) -> fm.Page:
    page = fm.Page(layout)
    _heading(page, book, heading)
    _paragraphs(page, book, text)
    return page


@dataclass
class ContentsRow:
    key: str              # part or chapter id, to find its page number
    title: str
    number: str = ""      # chapter number
    names: str = ""


def _contents(book: Book, layout: LayoutSettings, rows: list[ContentsRow], pages: dict[str, str]) -> fm.Page:
    words = LABELS[book_language(book)]
    page = fm.Page(layout)
    _heading(page, book, words["contents"])
    size = max(8, book.body_font_size - 1)
    table = page.doc.add_table(rows=0, cols=3)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = (13.0, page.text_width - 13 - 15, 15.0)
    for column, width in zip(table.columns, widths):
        column.width = Mm(width)

    def add(cells, bold=False):
        row = table.add_row()
        cant = OxmlElement("w:cantSplit")
        row._tr.get_or_add_trPr().append(cant)
        for n, (cell, width) in enumerate(zip(row.cells, widths)):
            cell.width = Mm(width)
            p = cell.paragraphs[0]
            p.alignment = fm.WD_ALIGN_PARAGRAPH.RIGHT if n == 2 else fm.LEFT
            p.paragraph_format.space_before = p.paragraph_format.space_after = Pt(2.5)
            lines = cells[n] if isinstance(cells[n], tuple) else (cells[n],)
            page.run(p, lines[0], size=size, bold=bold)
            for extra in lines[1:]:
                if extra:
                    q = cell.add_paragraph()
                    q.paragraph_format.space_after = Pt(3)
                    page.run(q, extra, size=size - 1, italic=True)
        return row

    head = add((words["no"], words["title"], words["page"]), bold=True)
    for cell in head.cells:
        borders = OxmlElement("w:tcBorders")
        bottom = OxmlElement("w:bottom")
        for key, value in (("val", "single"), ("sz", "6"), ("space", "0"), ("color", "000000")):
            bottom.set(qn(f"w:{key}"), value)
        borders.append(bottom)
        cell._tc.get_or_add_tcPr().append(borders)
    header = OxmlElement("w:tblHeader")
    head._tr.get_or_add_trPr().append(header)
    for row in rows:
        add((row.number, (row.title, row.names), pages.get(row.key, "")))
    return page


def _contributors(book: Book, layout: LayoutSettings) -> fm.Page:
    page = fm.Page(layout)
    _heading(page, book, label(book, "contributors"))
    malayalam = book_language(book) == "ml"
    for person in book.contributors:
        if not person.name.strip():
            continue
        role = ROLES_ML.get(person.role.strip().casefold(), person.role) if malayalam else person.role
        p = page.para(align=fm.LEFT, before=4)
        page.run(p, person.name.strip(), bold=True)
        if role:
            page.run(p, f" — {role}")
        for line in (person.affiliation, person.biography):
            if line.strip():
                page.para(line.strip(), align=fm.LEFT)
    return page


# --------------------------------------------------------------------------- parts

@dataclass
class Part:
    key: str
    title: str                                    # for the contents list and the bookmarks
    build: Callable[[LayoutSettings], fm.Page]
    starts_right: bool = True
    listed: bool = False                          # shown in the contents list


def contents_rows(book: Book) -> list[ContentsRow]:
    rows = [ContentsRow(k, label(book, k)) for k in FRONT_TEXTS if getattr(book, k).strip()]
    included = [c for c in book.chapters if c.include]
    rows += [ContentsRow(c.id, c.title, str(n), ", ".join(c.authors)) for n, c in enumerate(included, 1)]
    if any(c.name.strip() for c in book.contributors):
        rows.append(ContentsRow("contributors", label(book, "contributors")))
    return rows + [ContentsRow(k, label(book, k)) for k in BACK_TEXTS if getattr(book, k).strip()]


def front_parts(book: Book, pages: Callable[[], dict[str, str]]) -> list[Part]:
    parts = [Part("title", book.title, lambda lay: _title(book, lay)),
             Part("details", label(book, "details"), lambda lay: _details(book, lay), starts_right=False)]
    for key in ("dedication", "epigraph"):
        text = getattr(book, key)
        if text.strip():
            parts.append(Part(key, key.capitalize(), lambda lay, text=text: _centred_text(book, lay, text)))
    # The contents list comes before the foreword and preface, as in most books.
    parts.append(Part("contents", label(book, "contents"),
                      lambda lay: _contents(book, lay, contents_rows(book), pages())))
    return parts + _text_parts(book, FRONT_TEXTS)


def back_parts(book: Book) -> list[Part]:
    parts = _text_parts(book, BACK_TEXTS)
    if any(c.name.strip() for c in book.contributors):
        parts.insert(0, Part("contributors", label(book, "contributors"), lambda lay: _contributors(book, lay),
                             listed=True))
    return parts


def _text_parts(book: Book, keys) -> list[Part]:
    return [Part(key, label(book, key),
                 lambda lay, key=key: _text(book, lay, label(book, key), getattr(book, key)), listed=True)
            for key in keys if getattr(book, key).strip()]


def render(parts: list[Part], book: Book, folder: Path, verso: set[str]) -> dict[str, Path]:
    """All the pages in one LibreOffice run; verso = keys of parts that begin on a left-hand page."""
    if not parts:
        return {}
    return fm.render({f"matter_{p.key}": p.build(book_layout(book, p.key in verso)) for p in parts}, folder)
