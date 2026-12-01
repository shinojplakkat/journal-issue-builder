"""Reconstruct a reviewable Word draft from a PDF's searchable text and layout."""

from __future__ import annotations

import re
import statistics
from collections import Counter
from pathlib import Path

import pdfplumber
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

from ..pdfops import inspect


def extract_layout_pdf(source: Path, target: Path) -> tuple[list[str], list[str]]:
    """Create a page-sized text draft with approximate PDF paragraph geometry.

    Text is editable and paragraph groups are inferred from PDF line positions.
    Raster figures and detected tables are marked for manual restoration rather
    than silently represented as if they had been extracted.
    """
    lines = inspect.text_lines(source)
    if not lines:
        raise ValueError("This PDF has no extractable text. Run OCR first, then extract again.")

    with pdfplumber.open(source) as pdf:
        page_sizes = [(page.width, page.height) for page in pdf.pages]
        image_counts = [len(page.images) for page in pdf.pages]
        table_counts = []
        for page in pdf.pages:
            try:
                table_counts.append(len(page.find_tables()))
            except Exception:
                table_counts.append(0)

    repeated_edges: Counter[str] = Counter()
    for line in lines:
        height = page_sizes[line.page][1]
        normalized = re.sub(r"\s+", " ", line.text).strip().casefold()
        if normalized and (line.top < 42 or line.bottom > height - 90):
            repeated_edges[normalized] += 1

    pages: list[list] = [[] for _ in page_sizes]
    for line in lines:
        height = page_sizes[line.page][1]
        normalized = re.sub(r"\s+", " ", line.text).strip().casefold()
        if not normalized:
            continue
        if line.top < 42 or line.bottom > height - 90:
            if repeated_edges[normalized] >= 2 or (line.bottom > height - 90 and normalized.isdigit()):
                continue
        pages[line.page].append(line)

    # PDF text objects are not always stored in reading order. Scanned/OCR'd
    # pages commonly put the footer number before the body in the content
    # stream, which can glue the page number to the next page's first line.
    for page_lines in pages:
        page_lines.sort(key=lambda line: (line.top, line.x0))

    text_sizes = [line.size for page in pages for line in page if line.text.strip()]
    base_size = statistics.median(text_sizes) if text_sizes else 11.0
    document = Document()
    section = document.sections[0]
    width, height = page_sizes[0]
    section.page_width, section.page_height = Pt(width), Pt(height)
    section.top_margin = Pt(42)
    section.bottom_margin = Pt(42)
    section.left_margin = Pt(48)
    section.right_margin = Pt(48)
    normal = document.styles["Normal"]
    normal.font.name = "Liberation Serif"
    normal.font.size = Pt(base_size)

    flags: set[str] = set()
    warnings: list[str] = []
    empty_pages = [number + 1 for number, page_lines in enumerate(pages) if not page_lines]
    if empty_pages:
        shown = ", ".join(str(number) for number in empty_pages[:12])
        suffix = " and more" if len(empty_pages) > 12 else ""
        warnings.append(f"Blank or image-only source pages were preserved at pages {shown}{suffix}.")
    if len({(round(width, 1), round(height, 1)) for width, height in page_sizes}) > 1:
        warnings.append("Source pages have mixed dimensions; the extracted draft uses the first page size.")
    for page_number, page_lines in enumerate(pages):
        # Keep source-page cardinality, including fully blank/scanned pages.
        # A section per source page preserves mixed portrait/landscape geometry
        # and gives empty pages a real page boundary; paragraph breaks cannot
        # represent two consecutive empty pages reliably.
        if page_number > 0:
            width, height = page_sizes[page_number]
            section = document.add_section(WD_SECTION.NEW_PAGE)
            section.page_width, section.page_height = Pt(width), Pt(height)
            section.top_margin = Pt(42)
            section.bottom_margin = Pt(42)
            section.left_margin = Pt(48)
            section.right_margin = Pt(48)
        if not page_lines:
            continue
        groups: list[list] = []
        current = []
        for line in page_lines:
            if current:
                previous = current[-1]
                gap = line.top - previous.bottom
                size_change = abs(line.size - previous.size) > max(1.5, base_size * 0.18)
                # Many searchable PDFs use loose leading (for example 20 pt
                # baselines with 12 pt text). Treat that as line spacing, not
                # a new paragraph, while still splitting at paragraph gaps.
                # Compare the whitespace below a line, not its baseline step:
                # normal leading often leaves 8–10 pt below 12 pt text. A
                # lower threshold splits every OCR line into its own Word
                # paragraph, which then introduces paragraph spacing on every
                # line. Actual paragraph gaps are usually substantially larger.
                if gap > max(12.0, base_size * 1.25) or size_change:
                    groups.append(current)
                    current = []
            current.append(line)
        if current:
            groups.append(current)

        for group in groups:
            pieces = []
            for line in group:
                value = line.text.strip()
                if pieces and pieces[-1].endswith(("-", "‐")):
                    pieces[-1] = pieces[-1][:-1] + value
                else:
                    pieces.append(value)
            text = " ".join(pieces).strip()
            if not text:
                continue
            paragraph = document.add_paragraph()
            first_line = group[0]
            page_width = page_sizes[page_number][0]
            centered = abs(((first_line.x0 + first_line.x1) / 2) - page_width / 2) < page_width * 0.09
            if centered:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            elif first_line.x0 > 48:
                paragraph.paragraph_format.left_indent = Pt(max(0, first_line.x0 - 48))
            run = paragraph.add_run(text)
            run.font.name = "Liberation Serif"
            run.font.size = Pt(statistics.median(line.size for line in group))
        if image_counts[page_number]:
            flags.add("images")
            document.add_paragraph(
                f"[Source PDF page {page_number + 1}: {image_counts[page_number]} image(s) need manual restoration.]"
            )
        if table_counts[page_number]:
            flags.add("tables")
            document.add_paragraph(
                f"[Source PDF page {page_number + 1}: {table_counts[page_number]} table(s) need manual restoration.]"
            )

    target.parent.mkdir(parents=True, exist_ok=True)
    document.save(target)
    if "images" in flags:
        warnings.append("The extracted draft marks images for manual restoration; they are not embedded automatically.")
    if "tables" in flags:
        warnings.append("The extracted draft marks detected tables for manual restoration; inspect them against the PDF.")
    warnings.append("Review paragraph breaks, headings, and reading order against the original PDF before styling.")
    return sorted(flags), warnings
