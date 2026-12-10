"""Complete journal templates: design, page layout, covers and sample details.

Each template is modelled on common conventions of international scholarly
journals (it copies no publisher's branding):

- Humanities Classic: university-press style, single column, serif type,
  centred title block, picture cover with a title band, contents on the back.
- Contemporary Research: open, typographic design, left-aligned title block,
  shaded abstract, accent colour block on the cover.
- Two-column Research: science style, full-width title block followed by two
  columns of text, contents ("In this issue") on the front cover.
- Quiet Minimal, Kerala Heritage and Photographic (added in 0.13).

Used as "style sets" (keep my details ticked) a template changes only the
look: fonts, sizes, colours, covers, back cover, spine, the article first page
and the contents style. What is shown (dates, DOI, citation, page logo) and the
journal's own details are left as they are.

Choosing a template sets the design of everything. Unless the editor keeps
their own details, it also fills in the template's sample journal details.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .models import BoardMember, IssueSettings, JournalSettings, LayoutSettings


@dataclass
class Template:
    key: str
    name: str
    description: str
    primary: str
    accent: str
    pale: str
    cover_style: str
    page_size: str
    columns: int
    layout: dict
    journal: dict = field(default_factory=dict)       # sample details
    issue_title: str = ""
    cover_pattern: str = "solid"
    look: dict = field(default_factory=dict)          # the rest of the look (style sets, 0.13)


_BOARD = [
    BoardMember("Prof. Meera Raghavan", "Associate Editor", "Department of Theatre, Sample University, India"),
    BoardMember("Dr. Thomas Ellwood", "Editorial Board", "School of Arts, Example College, United Kingdom"),
    BoardMember("Prof. Lakshmi Varier", "Editorial Board", "Centre for Music Studies, Sample Institute, India"),
    BoardMember("Dr. Ana Morales", "Editorial Board", "Faculty of Humanities, Example University, Spain"),
    BoardMember("Dr. Kenji Watanabe", "Editorial Board", "Graduate School of Arts, Example University, Japan"),
]

_COMMON = {
    "publisher": "Sample University Press",
    "address": "Department of Publications, Sample University, Thrissur, Kerala 680001, India",
    "website": "https://journal.example.org",
    "email": "editor@journal.example.org",
    "editor_in_chief": "Prof. A. Example",
    "editors": ["Dr. B. Sample (Managing Editor)", "Dr. C. Example (Book Reviews Editor)"],
    "board": [m.to_dict() for m in _BOARD],
    "peer_review": ("All research articles in this journal have undergone rigorous double-blind "
                    "peer review by at least two independent referees."),
    "licence": ("Articles are published open access under a Creative Commons Attribution 4.0 "
                "International Licence (CC BY 4.0)."),
    "print_issn": "0000-0000",
    "e_issn": "0000-0019",
    "doi_prefix": "10.00000",
}

TEMPLATES: dict[str, Template] = {
    "classic": Template(
        key="classic",
        name="Humanities Classic",
        description="University-press style: single column, serif type, centred titles, "
                    "picture cover with a title band, contents on the back cover.",
        primary="#1F3A5F", accent="#B08D57", pale="#F4EFE6",
        cover_style="classic", page_size="6x9", columns=1,
        layout=dict(body_font="Liberation Serif", heading_font="Liberation Serif",
                    body_pt=10.5, line_pt=13.5, title_pt=16, subtitle_pt=12, h1_pt=11.5, h2_pt=10.5,
                    abstract_pt=9.5, ref_pt=9, footnote_pt=8.5, header_pt=8, number_pt=9,
                    margin_top=19, margin_bottom=21, margin_inside=20, margin_outside=16,
                    paragraph_alignment="justify", title_alignment="center", abstract_style="ruled",
                    header_on=True, header_left="journal", header_right="article",
                    number_position="outside", citation_line=True,
                    body_color="#111111", heading_color="#1F3A5F"),
        journal=dict(
            title="Studies in Performance and Heritage",
            short_title="Studies in Performance and Heritage",
            abbreviation="Stud. Perform. Herit.",
            frequency="Biannual",
            cover_tagline="A peer-reviewed journal of the performing arts and their traditions",
            aims_scope=("Studies in Performance and Heritage publishes research on the classical and "
                        "folk performing arts, their histories, pedagogies and living practices. The "
                        "journal welcomes historical, ethnographic, textual and practice-based studies, "
                        "and reviews of books, performances and archives."),
            back_cover_text="",
            copyright_text="© 2027 The authors. Published by Sample University Press.",
            notes_for_authors=("Submit articles of 6,000–8,000 words in DOC, DOCX or ODT format with an "
                               "abstract of up to 250 words and five keywords. References follow the MLA "
                               "Handbook (9th edition)."),
            reference_style="mla9",
        ),
        issue_title="Special Issue: Lineage, Memory and the Stage",
        cover_pattern="solid",
        look=dict(first_page_design="classic", authors_placement="below_title", contents_style="dots",
                  back_design="style", back_logo_position="none", spine_title="full",
                  spine_background="", spine_text_color="#FFFFFF", logo_outline=True),
    ),
    "contemporary": Template(
        key="contemporary",
        name="Contemporary Research",
        description="Open, modern design: left-aligned titles, sans-serif headings, shaded abstract, "
                    "typographic cover with an accent colour block.",
        primary="#0F4C5C", accent="#E36414", pale="#F5F7F8",
        cover_style="contemporary", page_size="170x240", columns=1,
        layout=dict(body_font="Liberation Serif", heading_font="Liberation Sans",
                    body_pt=10.5, line_pt=14, title_pt=17, subtitle_pt=12, h1_pt=12, h2_pt=10.5,
                    abstract_pt=9.5, ref_pt=9, footnote_pt=8.5, header_pt=8, number_pt=9,
                    margin_top=21, margin_bottom=22, margin_inside=22, margin_outside=18,
                    paragraph_alignment="left", title_alignment="left", abstract_style="shaded",
                    header_on=True, header_left="journal", header_right="article",
                    number_position="outside", citation_line=True,
                    body_color="#1F2937", heading_color="#0F4C5C"),
        journal=dict(
            title="Contemporary Arts and Culture Review",
            short_title="Contemporary Arts and Culture Review",
            abbreviation="Contemp. Arts Cult. Rev.",
            frequency="Quarterly",
            cover_tagline="Research · Criticism · Practice",
            aims_scope=("Contemporary Arts and Culture Review is an international, open-access journal "
                        "for research on contemporary arts, media and cultural practice. It publishes "
                        "research articles, short communications and critical reviews."),
            back_cover_text="",
            copyright_text="© 2027 The authors. Published by Sample University Press.",
            notes_for_authors=("Research articles: 5,000–7,000 words; short communications: up to 3,000 "
                               "words. Include an abstract of up to 200 words and 4–6 keywords. "
                               "References follow APA style (7th edition)."),
            reference_style="apa7",
        ),
        issue_title="",
        cover_pattern="solid",
        look=dict(first_page_design="modern", authors_placement="below_title", contents_style="right",
                  back_design="about", back_logo_position="bottom_left", spine_title="full",
                  spine_background="#E36414", spine_text_color="#FFFFFF", logo_outline=True),
    ),
    "research": Template(
        key="research",
        name="Two-column Research",
        description="Science-journal style on A4: full-width title and abstract, then two columns; "
                    "contents shown on the front cover.",
        primary="#003B71", accent="#00A3AD", pale="#EEF3F8",
        cover_style="research", page_size="A4", columns=2,
        layout=dict(body_font="Liberation Serif", heading_font="Liberation Sans",
                    body_pt=10, line_pt=12.5, title_pt=17, subtitle_pt=12, h1_pt=11, h2_pt=10,
                    abstract_pt=9.5, ref_pt=8.5, footnote_pt=8, header_pt=8, number_pt=9,
                    margin_top=22, margin_bottom=22, margin_inside=20, margin_outside=18,
                    column_gap_mm=7, paragraph_alignment="justify", title_alignment="left",
                    abstract_style="shaded", header_on=True, header_left="journal", header_right="article",
                    number_position="outside", citation_line=True,
                    body_color="#111111", heading_color="#003B71"),
        journal=dict(
            title="International Journal of Arts Research and Practice",
            short_title="Int. J. Arts Res. Pract.",
            abbreviation="Int. J. Arts Res. Pract.",
            frequency="Monthly",
            cover_tagline="",
            aims_scope=("The International Journal of Arts Research and Practice publishes original "
                        "empirical and methodological research on the arts, arts education and creative "
                        "practice, including quantitative, qualitative and mixed-methods studies."),
            back_cover_text="",
            copyright_text="© 2027 The authors. Published by Sample University Press.",
            notes_for_authors=("Manuscripts of up to 8,000 words, structured as Introduction, Methods, "
                               "Results and Discussion, with a structured abstract of up to 250 words. "
                               "References follow APA style (7th edition)."),
            reference_style="apa7",
        ),
        issue_title="",
        cover_pattern="solid",
        look=dict(first_page_design="boxed", authors_placement="left_column", contents_style="number_first",
                  back_design="notes", back_logo_position="bottom_center", spine_title="short",
                  spine_background="", spine_text_color="#FFFFFF", logo_outline=True),
    ),
    "minimal": Template(
        key="minimal",
        name="Quiet Minimal",
        description="White, spacious and typographic: large title on a plain cover, thin rules, "
                    "no pictures; page number after a dash in the contents.",
        primary="#222222", accent="#9A3B3B", pale="#FFFFFF",
        cover_style="minimal", page_size="170x240", columns=1,
        layout=dict(body_font="Liberation Serif", heading_font="Liberation Sans",
                    body_pt=10.5, line_pt=14, title_pt=18, subtitle_pt=12, h1_pt=11.5, h2_pt=10.5,
                    abstract_pt=9.5, ref_pt=9, footnote_pt=8.5, header_pt=7.5, number_pt=9,
                    margin_top=22, margin_bottom=24, margin_inside=22, margin_outside=20,
                    paragraph_alignment="left", title_alignment="left", abstract_style="ruled",
                    header_on=True, header_left="journal", header_right="article",
                    number_position="outside", citation_line=True,
                    body_color="#222222", heading_color="#222222"),
        journal=dict(
            title="Notes on Theatre and Movement",
            short_title="Notes on Theatre and Movement",
            abbreviation="Notes Theatre Mov.",
            frequency="Annual",
            cover_tagline="",
            aims_scope=("Notes on Theatre and Movement publishes essays, documentation and conversations "
                        "on theatre, dance and movement practice."),
            back_cover_text="",
            copyright_text="© 2027 The authors. Published by Sample University Press.",
            notes_for_authors="Essays of 4,000–7,000 words. References follow the MLA Handbook (9th edition).",
            reference_style="mla9",
        ),
        issue_title="",
        cover_pattern="solid",
        look=dict(first_page_design="ruled", authors_placement="below_title", contents_style="dash",
                  back_design="contact", back_logo_position="bottom_center", spine_title="full",
                  spine_background="#FFFFFF", spine_text_color="#222222", logo_outline=False),
    ),
    "heritage": Template(
        key="heritage",
        name="Kerala Heritage",
        description="Deep maroon with a gold double frame, centred serif titles, picture in a panel; "
                    "a traditional, festive look.",
        primary="#6B1E1E", accent="#C9A227", pale="#FBF5E6",
        cover_style="heritage", page_size="A4", columns=1,
        layout=dict(body_font="Liberation Serif", heading_font="Liberation Serif",
                    body_pt=11, line_pt=14.5, title_pt=18, subtitle_pt=13, h1_pt=12, h2_pt=11,
                    abstract_pt=10, ref_pt=9.5, footnote_pt=9, header_pt=8.5, number_pt=9.5,
                    margin_top=24, margin_bottom=24, margin_inside=25, margin_outside=20,
                    paragraph_alignment="justify", title_alignment="center", abstract_style="ruled",
                    header_on=True, header_left="journal", header_right="article",
                    number_position="centre", citation_line=True,
                    body_color="#1A1A1A", heading_color="#6B1E1E"),
        journal=dict(
            title="Journal of Classical Performing Arts",
            short_title="J. Class. Perform. Arts",
            abbreviation="J. Class. Perform. Arts",
            frequency="Biannual",
            cover_tagline="A bilingual journal of the classical arts of Kerala",
            aims_scope=("The Journal of Classical Performing Arts publishes research in English and "
                        "Malayalam on Kathakali, Koodiyattam, Mohiniyattam, Thullal and the music and "
                        "percussion traditions of Kerala."),
            back_cover_text="",
            copyright_text="© 2027 The authors. Published by Sample University Press.",
            notes_for_authors=("Articles in English or Malayalam, 5,000–8,000 words, with an abstract and "
                               "keywords. References follow the MLA Handbook (9th edition)."),
            reference_style="mla9",
        ),
        issue_title="",
        cover_pattern="solid",
        look=dict(first_page_design="classic", authors_placement="below_title", contents_style="dots",
                  back_design="style", back_logo_position="bottom_center", spine_title="full",
                  spine_background="", spine_text_color="#C9A227", logo_outline=True),
    ),
    "photo": Template(
        key="photo",
        name="Photographic",
        description="A full-bleed photograph on the cover with the title at the foot; modern article "
                    "pages; thin line leaders in the contents.",
        primary="#14213D", accent="#FCA311", pale="#F2F2F2",
        cover_style="photo", page_size="A4", columns=1,
        layout=dict(body_font="Liberation Serif", heading_font="Liberation Sans",
                    body_pt=10.5, line_pt=14, title_pt=18, subtitle_pt=12.5, h1_pt=12, h2_pt=10.5,
                    abstract_pt=9.5, ref_pt=9, footnote_pt=8.5, header_pt=8, number_pt=9,
                    margin_top=22, margin_bottom=22, margin_inside=22, margin_outside=18,
                    paragraph_alignment="justify", title_alignment="left", abstract_style="shaded",
                    header_on=True, header_left="journal", header_right="article",
                    number_position="outside", citation_line=True,
                    body_color="#111111", heading_color="#14213D"),
        journal=dict(
            title="Stage and Image",
            short_title="Stage and Image",
            abbreviation="Stage Image",
            frequency="Quarterly",
            cover_tagline="Performance, documentation and visual culture",
            aims_scope=("Stage and Image publishes research on performance documentation, photography "
                        "and film of the performing arts, and visual culture."),
            back_cover_text="",
            copyright_text="© 2027 The authors. Published by Sample University Press.",
            notes_for_authors=("Articles of 5,000–7,000 words with up to ten images. References follow APA "
                               "style (7th edition)."),
            reference_style="apa7",
        ),
        issue_title="",
        cover_pattern="solid",
        look=dict(first_page_design="modern", authors_placement="below_title", contents_style="line",
                  back_design="picture", back_logo_position="bottom_right", spine_title="short",
                  spine_background="#14213D", spine_text_color="#FCA311", logo_outline=True),
    ),
}

# The style sets (0.13) are these templates used with "keep my details": the look only.
STYLE_SETS = TEMPLATES

DEFAULT_TEMPLATE = "classic"


def template_for(journal: JournalSettings) -> Template | None:
    return TEMPLATES.get(journal.design_template)


def apply_template(key: str, journal: JournalSettings, issue: IssueSettings | None,
                   *, keep_details: bool) -> None:
    """Apply a template's design (and, unless kept, its sample details) in place."""
    t = TEMPLATES[key]
    journal.design_template = t.key
    journal.design_primary_color = t.primary
    journal.design_accent_color = t.accent
    journal.cover_style = t.cover_style
    journal.cover_title_color = "#FFFFFF"
    journal.cover_title_font = t.layout["heading_font"]
    journal.default_page_size = t.page_size
    journal.style_set = t.key
    for name in ("back_design", "back_logo_position", "spine_title", "spine_background", "spine_text_color",
                 "logo_outline"):
        if name in t.look:
            setattr(journal, name, t.look[name])
    if not keep_details:
        for name, value in {**_COMMON, **t.journal}.items():
            if name == "board":
                value = [BoardMember.from_dict(v) for v in value]
            setattr(journal, name, value)
    if issue is None:
        return
    layout = LayoutSettings.for_page_size(t.page_size)
    # Keep the editor's script fonts and parts choices; replace the typography.
    old = issue.layout
    for name in ("indic_font", "script_fonts", "script_sizes", "ocr_languages", "parts_on", "starts_on",
                 "roman_front_matter", "first_arabic_page", "blank_page_text", "enforce_journal_typography",
                 # what is shown (content choices) stays the editor's; a style changes only the look
                 "show_affiliations", "show_orcid", "show_email", "show_dates", "show_doi", "show_abstract",
                 "show_keywords", "cite_mla", "cite_apa", "page_logo_every_page", "page_logo_first_page",
                 "page_logo_position", "page_logo_size_mm"):
        if hasattr(old, name):
            setattr(layout, name, getattr(old, name))
    for name in ("first_page_design", "authors_placement", "contents_style"):
        if name in t.look:
            setattr(layout, name, t.look[name])
    layout.page_size = t.page_size
    layout.columns = t.columns
    for name, value in t.layout.items():
        setattr(layout, name, value)
    if old.print_arrangement in ("booklet_a4", "booklet_a3"):
        layout.print_arrangement = "binding"
    issue.layout = layout
    issue.pages_up_to_date = False
    issue.cover.front_background = t.primary
    issue.cover.back_background = t.pale
    issue.cover.front_pattern = t.cover_pattern
    issue.cover.back_pattern = "solid"
    if not keep_details:
        issue.title = t.issue_title


def sample_cover_art(key: str, target: Path, width_px: int = 1240, height_px: int = 1754) -> Path:
    """Draw an abstract cover picture in the template's colours (no copyrighted material)."""
    import math
    import random

    from PIL import Image, ImageDraw, ImageFilter

    t = TEMPLATES[key]
    rng = random.Random(sum(map(ord, key)))  # same picture every time

    def rgb(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
        value = value.lstrip("#")
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), alpha

    image = Image.new("RGBA", (width_px, height_px), rgb(t.primary))
    layer = Image.new("RGBA", image.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    w, h = width_px, height_px
    if key == "classic":
        # Warm lamp-like rings: a nod to the oil lamp of the performing stage.
        cx, cy = w * 0.5, h * 0.62
        for k in range(26, 0, -1):
            r = k * w * 0.032
            colour = rgb(t.accent, int(18 + 6 * (26 - k) ** 0.9)) if k % 2 else rgb("#F4D9A0", 22)
            d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=colour, width=max(2, w // 260))
        for k in range(64):
            a = 2 * math.pi * k / 64
            r1, r2 = w * 0.16, w * 0.46
            d.line([cx + r1 * math.cos(a), cy + r1 * math.sin(a), cx + r2 * math.cos(a), cy + r2 * math.sin(a)],
                   fill=rgb("#F4D9A0", 40), width=max(1, w // 500))
        d.ellipse([cx - w * 0.09, cy - w * 0.09, cx + w * 0.09, cy + w * 0.09], fill=rgb("#F2B544", 200))
    elif key == "contemporary":
        for _ in range(14):
            x, y = rng.uniform(-0.2, 1.0) * w, rng.uniform(-0.1, 1.0) * h
            s = rng.uniform(0.2, 0.6) * w
            colour = rng.choice([t.accent, "#FFFFFF", "#F2C14E", t.pale])
            if rng.random() < 0.5:
                d.rectangle([x, y, x + s, y + s * rng.uniform(0.4, 1.4)], fill=rgb(colour, rng.randint(40, 120)))
            else:
                d.ellipse([x, y, x + s, y + s], fill=rgb(colour, rng.randint(40, 110)))
    else:
        # Flowing lines and nodes: a research network.
        for k in range(28):
            y0 = h * (k / 28)
            points = [(x, y0 + math.sin(x / w * 6 + k * 0.4) * h * 0.04) for x in range(0, w + 20, 20)]
            d.line(points, fill=rgb(t.accent, 70 + k * 4), width=max(2, w // 400))
        for _ in range(60):
            x, y, r = rng.uniform(0, w), rng.uniform(0, h), rng.uniform(4, 14) * w / 1240
            d.ellipse([x - r, y - r, x + r, y + r], fill=rgb("#FFFFFF", 150))
    layer = layer.filter(ImageFilter.GaussianBlur(radius=max(1, w // 900)))
    image = Image.alpha_composite(image, layer).convert("RGB")
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, quality=90)
    return target


def sample_logo(key: str, target: Path, size_px: int = 600) -> Path:
    """A simple emblem in the template's colours for the sample journal."""
    from PIL import Image, ImageDraw

    t = TEMPLATES[key]

    def rgb(value: str) -> tuple[int, int, int]:
        value = value.lstrip("#")
        return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)

    image = Image.new("RGBA", (size_px, size_px), (0, 0, 0, 0))
    d = ImageDraw.Draw(image)
    s = size_px
    d.ellipse([s * 0.04, s * 0.04, s * 0.96, s * 0.96], fill=rgb(t.primary))
    d.ellipse([s * 0.12, s * 0.12, s * 0.88, s * 0.88], outline=rgb(t.accent), width=max(3, s // 40))
    # An open book
    d.polygon([(s * 0.24, s * 0.36), (s * 0.49, s * 0.42), (s * 0.49, s * 0.70), (s * 0.24, s * 0.64)],
              fill=(255, 255, 255))
    d.polygon([(s * 0.51, s * 0.42), (s * 0.76, s * 0.36), (s * 0.76, s * 0.64), (s * 0.51, s * 0.70)],
              fill=(235, 235, 235))
    d.ellipse([s * 0.44, s * 0.2, s * 0.56, s * 0.32], fill=rgb(t.accent))
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return target
