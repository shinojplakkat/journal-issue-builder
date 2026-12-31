"""Default settings (blueprint section 7).

Every number here is a starting value, not a constant. The editor can change
them later in the settings screen. All lengths are in millimetres.
"""

from dataclasses import dataclass


@dataclass
class PhysicalSettings:
    """Blueprint section 7.3. Measure the real paper and printer, then edit."""

    paper_thickness_mm: float = 0.1       # one sheet of 80 gsm paper
    glue_allowance_mm: float = 0.5
    bleed_mm: float = 3.0
    unprintable_edge_mm: float = 5.0
    gutter_staple_mm: float = 5.0
    gutter_glue_mm: float = 12.0
    min_spine_for_text_mm: float = 5.0
    abstract_word_limit: int = 250
    min_scaled_body_pt: float = 9.0
    min_image_dpi: int = 300
    stapled_page_warning: int = 60


# Page and sheet sizes as (width, height) in portrait orientation.
PAPER_SIZES_MM = {
    "A2": (420.0, 594.0),
    "A5": (148.0, 210.0),
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    # Common publisher trim sizes for journals
    "B5": (176.0, 250.0),
    "170x240": (170.0, 240.0),
    "6x9": (152.4, 228.6),
    # Books only
    "5.5x8.5": (139.7, 215.9),
    "5x8": (127.0, 203.2),
}

# Page sizes offered for journal issues, as (key, label)
PAGE_SIZE_CHOICES = [
    ("A5", "A5 (148 × 210 mm)"),
    ("6x9", "6 × 9 in (152 × 229 mm)"),
    ("170x240", "170 × 240 mm (publisher standard)"),
    ("B5", "B5 (176 × 250 mm)"),
    ("A4", "A4 (210 × 297 mm)"),
    ("A3", "A3 (297 × 420 mm)"),
]

# Sheet a stapled booklet is printed on: two pages side by side.
# Non-A sizes are printed centred on A3 and trimmed.
SHEET_FOR_BOOKLET = {"A5": "A4", "A4": "A3", "A3": "A2", "B5": "A3", "170x240": "A3", "6x9": "A3",
                     "5.5x8.5": "A3", "5x8": "A4"}
