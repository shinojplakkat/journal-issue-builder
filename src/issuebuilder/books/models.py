"""Persistent data models for books. Backwards-compatible JSON defaults are intentional."""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any


class Record:
    _list_types: dict[str, type] = {}

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None):
        obj = cls()
        for item in dataclasses.fields(cls):
            if not data or item.name not in data:
                continue
            value = data[item.name]
            current = getattr(obj, item.name)
            if isinstance(current, Record) and isinstance(value, dict):
                value = type(current).from_dict(value)
            elif item.name in cls._list_types and isinstance(value, list):
                child = cls._list_types[item.name]
                value = [child.from_dict(v) if isinstance(v, dict) else v for v in value]
            setattr(obj, item.name, value)
        return obj


@dataclass
class Contributor(Record):
    name: str = ""
    role: str = "Author"  # Author, Editor, Translator, Foreword, etc.
    affiliation: str = ""
    email: str = ""
    orcid: str = ""
    biography: str = ""


@dataclass
class Chapter(Record):
    id: str = ""
    title: str = ""
    subtitle: str = ""
    authors: list[str] = field(default_factory=list)
    source_file: str = ""
    source_name: str = ""
    abstract: str = ""
    keywords: list[str] = field(default_factory=list)
    doi: str = ""
    references_note: str = "Chapter references retained in source manuscript"
    part: str = ""
    include: bool = True


@dataclass
class Book(Record):
    _list_types = {"contributors": Contributor, "chapters": Chapter}

    version: int = 1
    id: str = ""
    title: str = ""
    subtitle: str = ""
    book_type: str = "edited"  # edited or monograph
    isbn_print: str = ""
    isbn_ebook: str = ""
    publisher: str = ""
    publisher_address: str = ""
    publication_place: str = ""
    publication_year: int = 2026
    edition: str = "First edition"
    language: str = "English"
    subject: str = ""
    series_title: str = ""
    series_number: str = ""
    price: str = ""
    copyright_holder: str = ""
    copyright_year: int = 2026
    copyright_statement: str = "All rights reserved."
    dedication: str = ""
    epigraph: str = ""
    foreword: str = ""
    preface: str = ""
    acknowledgements: str = ""
    introduction: str = ""
    appendices: str = ""
    glossary: str = ""
    bibliography: str = ""
    index_note: str = ""
    trim_size: str = "A5"
    margin_top_mm: float = 20
    margin_bottom_mm: float = 20
    margin_inside_mm: float = 22
    margin_outside_mm: float = 18
    insert_blank_pages: bool = True  # start each chapter on a right-hand page
    logo_image: str = ""
    logo_source: str = "custom"  # custom or journal (copied from the active journal)
    logo_position: str = "top_right"
    body_font: str = "Liberation Serif"
    heading_font: str = "Liberation Sans"
    body_font_size: float = 11
    heading_font_size: float = 16
    title_font_size: float = 22
    line_spacing_pt: float = 14.5
    paragraph_alignment: str = "justify"
    paragraph_space_after_pt: float = 0
    show_page_numbers: bool = True
    show_running_headers: bool = True
    page_number_position: str = "outside"
    contributors: list[Contributor] = field(default_factory=list)
    chapters: list[Chapter] = field(default_factory=list)
    # Cover, spine and printing (0.14.3)
    cover_style: str = "classic"            # cover/styles.STYLES
    cover_color: str = "#1F3A5F"
    cover_accent_color: str = "#B08D57"
    cover_front_image: str = ""             # files in the book's assets folder
    cover_back_image: str = ""
    back_cover_text: str = ""
    spine_style: str = "match"
    spine_text: str = ""                    # empty = title and author or editor
    spine_show_logo: bool = False
    make_print_files: bool = True
    binding: str = "glue"                   # glue or staple
    paper_gsm: float = 80
    paper_type: str = "ordinary"
    cover_gsm: float = 300
    cover_sheet: str = "auto"
    bleed_mm: float = 3
    measured_stack_mm: float = 0
    grayscale_interior: bool = True
    created_at: str = ""
    updated_at: str = ""


def isbn13_valid(value: str) -> bool:
    """Return True for a valid ISBN-13 (hyphens/spaces are ignored)."""
    compact = value.replace("-", "").replace(" ", "")
    if not compact.isdigit():
        return False
    digits = compact
    if len(digits) != 13:
        return False
    total = sum(int(ch) * (1 if i % 2 == 0 else 3) for i, ch in enumerate(digits[:12]))
    return (10 - total % 10) % 10 == int(digits[-1])


def normalise_isbn(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())
