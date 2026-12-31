"""Shared book trim sizes and page geometry."""

from __future__ import annotations

TRIM_SIZES_MM: dict[str, tuple[float, float]] = {
    "A5": (148.0, 210.0),
    "A4": (210.0, 297.0),
    "A3": (297.0, 420.0),
    "B5": (176.0, 250.0),
    "170x240": (170.0, 240.0),
    "6x9": (152.4, 228.6),
    "5.5x8.5": (139.7, 215.9),
    "5x8": (127.0, 203.2),
}

TRIM_SIZE_CHOICES = [
    ("A5", "A5 — 148 × 210 mm"),
    ("A4", "A4 — 210 × 297 mm"),
    ("A3", "A3 — 297 × 420 mm"),
    ("B5", "B5 — 176 × 250 mm"),
    ("170x240", "170 × 240 mm (publisher standard)"),
    ("6x9", "US trade — 6 × 9 in (152 × 229 mm)"),
    ("5.5x8.5", "5.5 × 8.5 in (140 × 216 mm)"),
    ("5x8", "5 × 8 in (127 × 203 mm)"),
]


def trim_size_mm(key: str) -> tuple[float, float]:
    """Return width and height, preserving compatibility with older settings."""
    return TRIM_SIZES_MM.get(key, TRIM_SIZES_MM["A5"])

