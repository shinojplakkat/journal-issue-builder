"""Data kept on disk as plain JSON: journal, issue and article (blueprint 3.4 and M1).

Each class can be turned into a dictionary (to_dict) and back (from_dict).
from_dict ignores unknown keys and fills missing ones with defaults, so files
written by an older or newer version still open.
"""

from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field
from typing import Any

FILE_VERSION = 1

RIGHT, LEFT, ANY = "right", "left", "any"
GLUE, STAPLE = "glue", "staple"

# How a Word article is turned into pages.
MODE_JOURNAL = "journal"    # restyled into the journal template
MODE_ORIGINAL = "original"  # author's own styles, only page size and margins changed
MODE_PDF = "pdf"            # submitted PDF, inserted unchanged (scaled if needed)

ARTICLE_TYPES = ["Research article", "Review article", "Book review", "Editorial", "Short communication"]
MONTHS = ["January", "February", "March", "April", "May", "June", "July",
          "August", "September", "October", "November", "December"]


class Record:
    """Shared to_dict / from_dict for all the dataclasses below."""

    # field name -> class of the items, for lists of records
    _list_types: dict[str, type] = {}

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)  # type: ignore[arg-type]

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None):
        data = data or {}
        obj = cls()  # every field has a default
        for f in dataclasses.fields(cls):  # type: ignore[arg-type]
            if f.name not in data:
                continue
            value = data[f.name]
            current = getattr(obj, f.name)
            if isinstance(current, Record) and isinstance(value, dict):
                value = type(current).from_dict(value)
            elif f.name in cls._list_types and isinstance(value, list):
                item_cls = cls._list_types[f.name]
                value = [item_cls.from_dict(v) if isinstance(v, dict) else v for v in value]
            elif isinstance(current, dict) and isinstance(value, dict):
                merged = dict(current)
                merged.update(value)
                value = merged
            setattr(obj, f.name, value)
        return obj


# --------------------------------------------------------------------------- journal

@dataclass
class BoardMember(Record):
    name: str = ""
    role: str = ""
    institution: str = ""


SAMPLE_PUBLISHERS = ("Sample Publisher", "Sample University Press")


def copyright_statement(journal) -> str:
    """The copyright line with the journal's own publisher in place of the sample one."""
    text = (getattr(journal, "copyright_text", "") or "").strip()
    publisher = (getattr(journal, "publisher", "") or "").strip()
    if publisher and publisher not in SAMPLE_PUBLISHERS:
        for sample in SAMPLE_PUBLISHERS:
            text = text.replace(sample, publisher)
    return text


def months_between_issues(frequency: str) -> int:
    """Months from one issue to the next for a frequency as typed ('Bi-monthly', 'Half yearly', ...)."""
    import re

    word = re.sub(r"[^a-z]", "", (frequency or "").lower())
    table = {"annual": 12, "annually": 12, "yearly": 12, "biannual": 6, "biannually": 6, "semiannual": 6,
             "semiannually": 6, "halfyearly": 6, "twiceayear": 6, "triannual": 4, "thriceayear": 4,
             "quarterly": 3, "bimonthly": 2, "everytwomonths": 2, "monthly": 1}
    return table.get(word, 6)


@dataclass
class JournalSettings(Record):
    """Publication details (M1). Sample values; the editor replaces them."""

    _list_types = {"board": BoardMember}

    version: int = FILE_VERSION
    title: str = "Sample Journal of Arts and Humanities"
    short_title: str = "Sample Journal"
    abbreviation: str = "Sample J. Arts Hum."
    print_issn: str = "0000-0000"
    e_issn: str = "0000-0019"
    publisher: str = "Sample Publisher"
    address: str = "Street, City, State, PIN, Country"
    website: str = "https://www.example.org"
    email: str = "editor@example.org"
    editor_in_chief: str = "Dr. Editor Name"
    editors: list[str] = field(default_factory=lambda: ["Dr. Associate Editor One", "Dr. Associate Editor Two"])
    board: list[BoardMember] = field(default_factory=lambda: [
        BoardMember("Prof. Board Member One", "Member", "University One"),
        BoardMember("Prof. Board Member Two", "Member", "Institute Two"),
    ])
    frequency: str = "Biannual"
    aims_scope: str = ("The journal publishes peer-reviewed research articles, review articles "
                       "and book reviews in the arts and humanities.")
    peer_review: str = "All research articles in this journal undergo double-blind peer review."
    copyright_text: str = "© The authors. Published by Sample Publisher."
    licence: str = ("This work is licensed under a Creative Commons Attribution 4.0 "
                    "International Licence (CC BY 4.0).")
    logo: str = ""                 # file name inside the journal's assets folder
    doi_prefix: str = ""           # optional, e.g. 10.12345
    default_page_size: str = "A5"
    default_binding: str = STAPLE
    notes_for_authors: str = ("Manuscripts should be submitted in DOC, DOCX or ODT format with an "
                              "abstract of not more than 250 words and five keywords.")
    # The selected visual system is journal-wide; issue details and page text
    # remain editable in the journal and issue screens.
    design_template: str = "classic"
    design_primary_color: str = "#17324D"
    design_accent_color: str = "#B58A3A"
    cover_tagline: str = ""
    cover_layout: str = "classic"
    cover_title_position: str = "center"
    cover_logo_position: str = "top_right"
    cover_text_alignment: str = "center"
    cover_title_font: str = "Liberation Sans"
    cover_title_color: str = "#FFFFFF"
    cover_show_tagline: bool = True
    cover_logo_offset_x_mm: float = 0
    cover_logo_offset_y_mm: float = 0
    back_cover_text: str = ""
    cover_style: str = "legacy"        # legacy, classic, contemporary, research (see cover/styles.py)
    reference_style: str = "mla9"      # mla9 or apa7, for every article of the journal
    contents_heading: str = "Contents"
    editorial_heading: str = "Editorial Board"
    saved_with_version: str = ""       # program version that last saved the journal
    cover_parts: dict[str, bool] = field(default_factory=dict)   # cover/styles.COVER_PARTS; missing = shown
    # Spine (glue binding): what it shows. The issue's own spine text, if typed, replaces it.
    spine_title: str = "full"          # full, short or none
    spine_show_volume: bool = True     # Vol. 3, No. 2
    spine_show_year: bool = True
    spine_show_logo: bool = False
    spine_style: str = "match"         # match (the cover style) or one of cover/styles.STYLES
    spine_background: str = ""         # empty = the spine style's own colour
    spine_text_color: str = "#FFFFFF"
    # 0.13: logo, back cover, language, labels, ISSN labels, style set
    logo_outline: bool = True
    logo_colours: dict[str, str] = field(default_factory=dict)   # front/back/spine/pages -> original/auto/#hex
    back_logo_position: str = "none"   # none, bottom_center, bottom_left, bottom_right
    back_design: str = "style"         # style, about, contact, notes, picture
    language: str = "bilingual"        # en, ml or bilingual
    labels_ml: dict[str, str] = field(default_factory=dict)      # Malayalam wording typed by the editors
    issn_labels: str = "p"             # p (p-ISSN / e-ISSN), words, brackets
    issn_known: bool = False           # an ISSN was entered at some time: from then on the checks expect one
    style_set: str = ""                # last ready-made style chosen (for the gallery)


# --------------------------------------------------------------------------- issue settings

@dataclass
class LayoutSettings(Record):
    """Typography and page profile (M8, section 7). All lengths in millimetres."""

    page_size: str = "A5"
    print_arrangement: str = "binding"  # binding, booklet_a4 (A5 pages), booklet_a3 (A4 pages)
    body_font: str = "Liberation Serif"      # Times-like, installed with LibreOffice
    heading_font: str = "Liberation Sans"    # Arial-like
    indic_font: str = "Manjari"
    script_fonts: dict[str, str] = field(default_factory=dict)
    script_sizes: dict[str, float] = field(default_factory=dict)
    enforce_journal_typography: bool = True
    ocr_languages: str = "eng"
    body_pt: float = 11
    line_pt: float = 14
    paragraph_alignment: str = "justify"  # left, center, right, justify
    body_color: str = "#1F2937"
    heading_color: str = "#17324D"
    paragraph_space_after_pt: float = 0
    columns: int = 1                  # 1 or 2 columns of body text (title block stays full width)
    column_gap_mm: float = 6
    title_alignment: str = "center"   # article title block: center or left
    abstract_style: str = "plain"     # plain, shaded or ruled
    # Article first page (0.12): design, what is shown, where the authors go.
    first_page_design: str = "classic"   # classic, modern, boxed, ruled, compact
    authors_placement: str = "below_title"   # below_title or left_column
    table_style: str = "shaded"          # shaded, lines, grid or keep (tables as submitted)
    style_captions: bool = True          # recognise and style "Figure 1", "Table 2", ചിത്രം, चित्र ... captions
    show_affiliations: bool = True
    show_orcid: bool = True
    show_email: bool = True
    show_dates: bool = True
    show_doi: bool = True
    show_abstract: bool = True
    show_keywords: bool = True
    cite_mla: bool = False            # "How to cite this article" in MLA 9
    cite_apa: bool = False            # ... and/or APA 7
    contents_style: str = "dots"      # dots, right, number_first, line, dash
    # A very small journal logo on the pages (0.12).
    page_logo_every_page: bool = False
    page_logo_first_page: bool = False
    page_logo_position: str = "top_outside"   # top_/bottom_ + left, center, right, outside, inside
    page_logo_size_mm: float = 5.0
    title_pt: float = 15
    subtitle_pt: float = 12
    h1_pt: float = 12
    h2_pt: float = 11
    abstract_pt: float = 10
    ref_pt: float = 9
    footnote_pt: float = 9
    header_pt: float = 8
    number_pt: float = 9
    margin_top: float = 18
    margin_bottom: float = 20
    margin_inside: float = 20
    margin_outside: float = 15
    # Header and footer (M14)
    header_on: bool = True
    header_left: str = "journal"      # left pages: "journal" short title, "article", or "none"
    header_right: str = "article"     # right pages
    header_first_page: bool = False   # header on the first page of each article
    number_position: str = "outside"  # "centre" or "outside"
    citation_line: bool = True        # journal, volume, pages and DOI on each article's first page
    # Numbering (M7)
    roman_front_matter: bool = True
    first_arabic_page: int = 1
    blank_page_text: bool = False     # "This page intentionally left blank"
    # Which parts appear, and on which side they start (M7)
    parts_on: dict[str, bool] = field(default_factory=lambda: {
        "inside_front_cover": False, "title_page": True, "imprint": True, "masthead": True, "contents": True,
        "aims_scope": False, "notes_for_authors": False,
        "inside_back_cover": False,
    })
    starts_on: dict[str, str] = field(default_factory=lambda: {
        "inside_front_cover": LEFT, "title_page": RIGHT, "imprint": LEFT, "masthead": RIGHT, "contents": RIGHT,
        "article": RIGHT, "aims_scope": RIGHT, "notes_for_authors": RIGHT,
        "inside_back_cover": LEFT,
    })

    @classmethod
    def for_page_size(cls, size: str) -> "LayoutSettings":
        """Defaults from blueprint 7.1 (A5) and 7.2 (A4)."""
        if size == "A3":
            return cls(page_size="A3", body_pt=14, line_pt=18, title_pt=20, subtitle_pt=16,
                       h1_pt=16, h2_pt=14, abstract_pt=12, ref_pt=11, footnote_pt=11,
                       header_pt=10, number_pt=11, margin_top=30, margin_bottom=30,
                       margin_inside=35, margin_outside=28)
        if size in ("B5", "170x240"):
            return cls(page_size=size, body_pt=10.5, line_pt=13.5, title_pt=16, subtitle_pt=12,
                       h1_pt=12, h2_pt=11, abstract_pt=9.5, ref_pt=9, footnote_pt=8.5,
                       header_pt=8, number_pt=9, margin_top=20, margin_bottom=22,
                       margin_inside=22, margin_outside=18)
        if size == "6x9":
            return cls(page_size=size, margin_top=18, margin_bottom=20, margin_inside=19,
                       margin_outside=16)
        if size == "A4":
            return cls(page_size="A4", body_pt=12, line_pt=15, title_pt=16, subtitle_pt=13,
                       h1_pt=13, h2_pt=12, abstract_pt=10, ref_pt=10, footnote_pt=10,
                       header_pt=9, number_pt=10, margin_top=25, margin_bottom=25,
                       margin_inside=28, margin_outside=22)
        return cls()


@dataclass
class PrintSettings(Record):
    """Print outputs (M10) and physical values (7.3)."""

    binding_mode: str = STAPLE
    gutter_staple_mm: float = 5
    gutter_glue_mm: float = 12
    grayscale: bool = True
    paper_thickness_mm: float = 0.1
    # 0.13: paper by GSM and type; the thickness above is worked out from them
    paper_gsm: float = 80
    paper_type: str = "ordinary"      # ordinary, acid_free, art (coated)
    cover_gsm: float = 300
    glue_allowance_mm: float = 0.5
    bleed_mm: float = 3
    unprintable_edge_mm: float = 5
    min_spine_for_text_mm: float = 5
    measured_stack_mm: float = 0       # 0 = not measured, use paper thickness
    stapled_page_warning: int = 60
    crop_marks: bool = True
    paper_profiles: dict = field(default_factory=dict)
    flip_choice: bool = False          # True: the duplex edge in the profiles was chosen by the person


@dataclass
class CoverSettings(Record):
    front_image: str = ""          # file inside the issue's assets folder
    back_image: str = ""           # empty = generated from journal details
    front_background: str = "#17324d"
    back_background: str = "#f2eee5"
    front_pattern: str = "solid"
    back_pattern: str = "solid"
    spine_text: str = ""           # empty = automatic (short title, volume, issue, year)
    offprint_line: bool = True
    logo_image: str = ""
    logo_position: str = "top_right"
    details_position: str = "middle"
    journal_name_single_line: bool = True
    issue_details_one_line: bool = True
    detail_positions: dict[str, str] = field(default_factory=lambda: {
        "journal_name": "top", "issue_name": "top", "volume": "top", "issue_number": "top",
        "month": "top", "year": "top", "publisher": "bottom", "website": "bottom",
        "email": "bottom", "print_issn": "bottom", "online_issn": "bottom",
    })


@dataclass
class ExportSettings(Record):
    electronic_issue: bool = True
    electronic_articles: bool = True
    pdfa_electronic: bool = False
    keep_blank_pages: bool = False
    include_covers_in_electronic: bool = True
    print_interior: bool = True
    print_cover: bool = True
    complete_cover: bool = True        # front, spine and back on one sheet (any binding)
    cover_sheet: str = "auto"          # auto (A3, else SRA3), A3, SRA3, 13x19, exact
    proof_watermark: bool = False
    final_export: bool = False         # the published version: marks the articles Published in the register
    publishing_files: bool = True     # Zenodo upload sets, DOAJ XML, CSV, RIS, BibTeX, JATS
    tagged_pdf: bool = True           # accessible (tagged) article PDFs from LibreOffice
    abstract_word_limit: int = 250
    min_scaled_body_pt: float = 9
    min_image_dpi: int = 300


@dataclass
class IssueSettings(Record):
    version: int = FILE_VERSION
    volume: int = 1
    number: int = 1
    month: str = "January"
    year: int = 2027
    title: str = ""                # optional special-issue title
    inside_front_cover: str = ""   # optional notes or advertisement
    inside_back_cover: str = ""    # optional notes or advertisement
    article_order: list[str] = field(default_factory=list)
    pages_up_to_date: bool = False
    layout: LayoutSettings = field(default_factory=LayoutSettings)
    printing: PrintSettings = field(default_factory=PrintSettings)
    cover: CoverSettings = field(default_factory=CoverSettings)
    export: ExportSettings = field(default_factory=ExportSettings)
    language: str = "auto"         # auto, en, ml, mixed (settings/labels.py)
    resolved_language: str = "en"  # worked out from the articles at layout time

    @property
    def slug(self) -> str:
        return f"vol{self.volume}-issue{self.number}"

    @property
    def label(self) -> str:
        return f"Volume {self.volume}, Issue {self.number}, {self.month} {self.year}"


# --------------------------------------------------------------------------- article

@dataclass
class Author(Record):
    name: str = ""
    orcid: str = ""
    affiliation: str = ""
    email: str = ""
    corresponding: bool = False


@dataclass
class Block(Record):
    """One labelled paragraph of a Word article (M4)."""

    i: int = 0                 # paragraph index in the Word file
    text: str = ""
    label: str = "body"
    confidence: float = 0.5
    confirmed: bool = False
    source_indices: list[int] = field(default_factory=list)
    reference_style: str = ""
    italic_terms: list[str] = field(default_factory=list)
    reference_status: str = "unchecked"
    reference_source: str = ""
    reference_match: str = ""
    reference_match_url: str = ""
    reference_score: float = 0.0
    reference_saved: bool = False


@dataclass
class Article(Record):
    _list_types = {"authors": Author, "blocks": Block}

    version: int = FILE_VERSION
    id: str = ""
    source_file: str = ""      # relative to the issue folder, inside originals/
    processed_file: str = ""   # optional OCR searchable PDF copy relative to the issue folder
    extracted_file: str = ""   # reconstructed editable text/layout draft for a submitted PDF
    source_kind: str = ""      # "word" or "pdf"
    pdf_text_status: str = ""  # searchable, ocr_required, ocr_complete or extracted
    source_name: str = ""      # the file name the author sent
    source_hash: str = ""      # SHA-256, to catch the same article in two issues
    type: str = "Research article"
    title: str = ""
    subtitle: str = ""
    short_title: str = ""      # for running headers; Latin letters print best
    authors: list[Author] = field(default_factory=list)
    abstract: str = ""
    keywords: list[str] = field(default_factory=list)
    dates: dict[str, str] = field(default_factory=lambda: {"received": "", "accepted": "", "published": ""})
    doi: str = ""
    blocks: list[Block] = field(default_factory=list)
    correction_log: list[dict[str, str]] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)       # tables, images, footnotes ...
    warnings: list[str] = field(default_factory=list)
    review_status: str = "needs_review"  # needs_review, reviewed, keep_original
    mode: str = MODE_JOURNAL
    starts_on: str = RIGHT
    stamp_numbers: bool = True           # add issue page numbers on this article's pages
    alt_texts: list[str] = field(default_factory=list)   # image descriptions, in document order
    landscape_tables: bool = False       # put very wide tables on landscape pages
    import_status: str = "ok"            # ok or error
    import_message: str = ""
    page_count: int = 0
    start_page: int | None = None
    end_page: int | None = None

    @property
    def author_names(self) -> str:
        names = [a.name for a in self.authors if a.name.strip()]
        if len(names) <= 2:
            return " and ".join(names)
        return ", ".join(names[:-1]) + " and " + names[-1]

    @property
    def first_author_surname(self) -> str:
        if not self.authors or not self.authors[0].name.strip():
            return "Author"
        words = self.authors[0].name.strip().split()
        # "Anil Kumar R." / "Shinoj P.V.": the surname is the last word that is not an initial.
        full = [w for w in words if len(w.replace(".", "")) > 2 or not w.endswith(".")]
        return (full or words)[-1]

    def header_title(self) -> str:
        text = self.short_title or self.title
        return text if len(text) <= 60 else text[:57].rstrip() + "..."
