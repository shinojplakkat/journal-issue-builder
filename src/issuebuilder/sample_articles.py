"""Invented sample articles (Word files) for template previews and the self-test.

The text is made up; no real author's work is used.
"""

from __future__ import annotations

import random
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Mm, Pt

WORDS = ("performance tradition rhythm gesture text audience archive memory form training lineage "
         "interpretation body voice stage manuscript repertoire aesthetic practice community narrative "
         "composition movement teacher student culture history method").split()

ARTICLES = [
    ("Rhythm and Memory in Classical Performance Training", ["Priya Nair", "Rahul Menon"]),
    ("Teaching Lineages: A Study of the Gurukula Method", ["Anitha K. Rao"]),
]


def _sentence(rng: random.Random, n: int) -> str:
    return " ".join(rng.choice(WORDS) for _ in range(n)).capitalize() + "."


def _paragraph(rng: random.Random, count: int) -> str:
    return " ".join(_sentence(rng, rng.randint(9, 17)) for _ in range(count))


def _figure(path: Path) -> Path:
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (1200, 560), (236, 240, 245))
    d = ImageDraw.Draw(image)
    values = [42, 65, 51, 78, 60, 88]
    for k, v in enumerate(values):
        x = 110 + k * 170
        d.rectangle([x, 500 - v * 5, x + 100, 500], fill=(31, 58, 95))
    d.line([80, 500, 1150, 500], fill=(60, 60, 60), width=3)
    image.save(path)
    return path


def write_article(path: Path, seed: int, title: str, authors: list[str]) -> Path:
    rng = random.Random(seed)
    doc = Document()
    for section in doc.sections:
        section.page_width, section.page_height = Mm(210), Mm(297)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(12)
    p = doc.add_paragraph()
    run = p.add_run(title)
    run.bold, run.font.size = True, Pt(16)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for k, name in enumerate(authors, 1):
        p.add_run(name)
        p.add_run(str(k) + ("*" if k == 1 else "")).font.superscript = True
        if k < len(authors):
            p.add_run(", ")
    for k, _ in enumerate(authors, 1):
        q = doc.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.CENTER
        q.add_run(str(k)).font.superscript = True
        q.add_run(f"Department of Performing Arts, Sample University {k}, Kerala, India")
    doc.add_paragraph("ORCID: 0000-0002-1825-0097").alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.add_paragraph("Email: first.author@example.org").alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph()
    p.add_run("Abstract: ").bold = True
    p.add_run(_paragraph(rng, 5))
    p = doc.add_paragraph()
    p.add_run("Keywords: ").bold = True
    p.add_run(", ".join(rng.sample(WORDS, 5)))
    for s in range(1, 4):
        doc.add_heading(f"{s}. {_sentence(rng, 3)[:-1]}", level=1)
        for _ in range(3):
            para = doc.add_paragraph(_paragraph(rng, rng.randint(4, 7)))
            para.add_run(" The ")
            para.add_run("Natyashastra").italic = True
            para.add_run(" is discussed here.")
        if s == 1 and seed == 1:
            doc.add_picture(str(_figure(path.with_suffix(".png"))), width=Mm(150))
            doc.add_paragraph("Figure 1: " + _sentence(rng, 6))
        if s == 2:
            doc.add_heading(f"{s}.1 {_sentence(rng, 3)[:-1]}", level=2)
            doc.add_paragraph(_paragraph(rng, 5))
    doc.add_heading("References", level=1)
    for k in range(6):
        ref = doc.add_paragraph(f"{rng.choice(['Nair', 'Menon', 'Rao', 'Smith', 'Iyer'])}, "
                                f"{rng.choice('ABCKPRS')}. {2000 + 3 * k}. ")
        ref.add_run(_sentence(rng, 6)[:-1]).italic = True
        ref.add_run(". Sample Press.")
    doc.save(str(path))
    path.with_suffix(".png").unlink(missing_ok=True)
    return path


def write_samples(folder: Path) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    return [write_article(folder / f"sample_{n}.docx", n, title, authors)
            for n, (title, authors) in enumerate(ARTICLES, 1)]
