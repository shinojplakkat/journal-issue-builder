"""0.12: old journals stay intact, version check, citations, first-page designs, page logo, covers."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pikepdf
import pytest

from issuebuilder.settings.load_save import JournalFolder
from issuebuilder.settings.models import Article, Author, IssueSettings, JournalSettings
from issuebuilder.tools.libreoffice import LIBREOFFICE

OLD = Path(__file__).parent / "data" / "journal_0_9_10"
needs_libreoffice = pytest.mark.skipif(LIBREOFFICE.find() is None, reason="LibreOffice is not installed")


@pytest.fixture()
def old_journal(tmp_path, monkeypatch):
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    target = tmp_path / "journal"
    shutil.copytree(OLD, target)
    return JournalFolder.create(target)


def test_journal_from_0_9_10_opens_intact(old_journal):
    """Everything made by an older version is read back unchanged."""
    before = {p.relative_to(OLD).as_posix(): json.loads(p.read_text(encoding="utf-8"))
              for p in OLD.rglob("*.json")}
    journal = old_journal.load_journal()
    assert journal.title == before["journal.json"]["title"]
    issues = old_journal.list_issues()
    assert len(issues) == 1
    issue = issues[0].load()
    assert (issue.volume, issue.number) == (3, 2)
    articles = issues[0].load_articles(issue)
    assert [a.title for a in articles] == ["A Study of Rasa"]
    stored = before["issues/vol3-issue2/articles/a01/article.json"]
    assert articles[0].authors[0].name == stored["authors"][0]["name"]
    assert len(articles[0].blocks) == len(stored["blocks"])
    # New settings get their defaults.
    assert issue.layout.first_page_design == "classic" and not issue.layout.cite_mla


def test_first_open_by_new_version_backs_up_and_newer_warns(old_journal):
    from issuebuilder import __version__
    from issuebuilder.safety import check_program_version, list_backups

    kind, notes = check_program_version(old_journal)
    assert kind == "upgraded" and list_backups(old_journal)
    assert old_journal.load_journal().saved_with_version == __version__
    assert check_program_version(old_journal)[0] == "same"
    journal = old_journal.load_journal()
    data = journal.to_dict() | {"saved_with_version": "99.0.0"}
    old_journal.journal_file.write_text(json.dumps(data), encoding="utf-8")
    kind, notes = check_program_version(old_journal)
    assert kind == "newer" and "99.0.0" in notes[0]


@needs_libreoffice
def test_old_journal_exports(old_journal):
    from issuebuilder.outputs.export import run_export

    issue = old_journal.list_issues()[0]
    result = run_export(old_journal, issue, lambda message: None, force=True)
    assert result.ok, result.notes
    assert not [n for n in result.notes if "cover text" in n], "old covers fit on the page now"


def test_citations():
    from issuebuilder import citation

    journal, issue = JournalSettings(title="Studies in Performance"), IssueSettings(volume=3, number=2, year=2027)
    article = Article(title="Rasa and Bhava", subtitle="A Study", doi="10.5281/zenodo.1", start_page=11,
                      end_page=24, authors=[Author(name="Dr. Priya Nair"), Author(name="Rahul Krishnan")])
    mla = citation.as_text(citation.mla(article, journal, issue))
    apa = citation.as_text(citation.apa(article, journal, issue))
    assert mla == ("Nair, Priya, and Rahul Krishnan. “Rasa and Bhava: A Study.” Studies in Performance, "
                   "vol. 3, no. 2, 2027, pp. 11–24. https://doi.org/10.5281/zenodo.1.")
    assert apa == ("Nair, P., & Krishnan, R. (2027). Rasa and Bhava: A Study. Studies in Performance, 3(2), "
                   "11–24. https://doi.org/10.5281/zenodo.1")
    assert ("Studies in Performance", True) in citation.mla(article, journal, issue)
    article.authors.append(Author(name="Anu K"))
    assert "Nair, Priya, et al." in citation.as_text(citation.mla(article, journal, issue))
    ml = Article(title="കഥകളി", authors=[Author(name="രാധിക മേനോൻ")])
    assert citation.as_text(citation.mla(ml, journal, issue)).startswith("രാധിക മേനോൻ. “കഥകളി.”")


def test_page_logo_positions():
    from issuebuilder.pdfops.stamp import LOGO_POSITIONS, StampStyle, logo_box

    style = StampStyle(logo_size_mm=5)
    for key in LOGO_POSITIONS:
        style.logo_position = key
        x, y, w, h, edge, side = logo_box(style, True, 50, 350, 500, 30, 1.0)
        assert 50 <= x and x + w <= 350 and abs(h - 5 * 2.8346) < 0.1
        assert edge == key.split("_")[0]
    style.logo_position = "top_outside"
    assert logo_box(style, True, 50, 350, 500, 30, 1.0)[5] == "right"
    assert logo_box(style, False, 50, 350, 500, 30, 1.0)[5] == "left"


def test_page_logo_drawn(tmp_path):
    from PIL import Image

    from issuebuilder.pdfops.stamp import Stamp, StampStyle, overlay_pdf

    logo = tmp_path / "logo.png"
    Image.new("RGB", (60, 60), "navy").save(logo)
    data, _links = overlay_pdf([Stamp(148, 210, True, number="1", header="Journal", logo=True),
                                Stamp(148, 210, False, number="2", header="Journal")],
                               StampStyle(logo_path=str(logo)))
    import io
    pdf = pikepdf.open(io.BytesIO(data))
    def pictures(page):
        resources = page.obj.get("/Resources", {})
        return len(resources.get("/XObject", {}))
    assert pictures(pdf.pages[0]) == 1 and pictures(pdf.pages[1]) == 0


@needs_libreoffice
@pytest.mark.parametrize("design,placement", [("classic", "below_title"), ("modern", "left_column"),
                                              ("boxed", "below_title"), ("ruled", "below_title"),
                                              ("compact", "left_column")])
def test_first_page_designs(tmp_path, design, placement):
    from docx import Document

    from issuebuilder import citation
    from issuebuilder.analyzer.blocks import analyze_word
    from issuebuilder.builder.word_layout import prepare_word
    from issuebuilder.sample_articles import write_article
    from issuebuilder.settings.models import LayoutSettings

    source = write_article(tmp_path / "a.docx", 3, "Rasa and Bhava in Kathakali", ["Priya Nair", "Rahul K"])
    blocks, flags, _size = analyze_word(source)
    article = Article(id="a01", title="Rasa and Bhava in Kathakali", blocks=blocks, flags=flags,
                      authors=[Author(name="Priya Nair"), Author(name="Rahul K")], doi="10.5281/zenodo.9",
                      dates={"received": "2026-09-01"}, start_page=1, end_page=6)
    article.cite_pieces = {"mla": citation.mla(article, JournalSettings(), IssueSettings()),
                           "apa": citation.apa(article, JournalSettings(), IssueSettings())}
    layout = LayoutSettings(first_page_design=design, authors_placement=placement, cite_mla=True, cite_apa=True,
                            show_email=False)
    target = prepare_word(source, tmp_path / "out.docx", article, layout)
    doc = Document(str(target))
    text = "\n".join(p.text for p in doc.paragraphs)
    for table in doc.tables:
        text += "\n" + "\n".join(c.text for row in table.rows for c in row.cells)
    assert "How to cite this article" in text and "1–6" in text
    assert "MLA:" in text and "APA:" in text
    assert "@example" not in text, "e-mail hidden"
    if placement == "left_column":
        assert doc.tables and "Priya" in doc.tables[0].cell(0, 0).text


@needs_libreoffice
def test_six_cover_designs_and_spine(tmp_path):
    from issuebuilder.cover.styles import STYLES, build_covers
    from issuebuilder.cover.wrap import spine_pdf, spine_text

    journal, issue = JournalSettings(title="മലയാള ഗവേഷണ പത്രിക"), IssueSettings()
    journal.cover_parts = {"front_issn": False, "back_contents": False}
    assert len(STYLES) == 6
    for style in STYLES:
        front, back, notes = build_covers(style, journal, issue, [], tmp_path / style, None, None, None)
        assert front.is_file() and back.is_file() and not notes, (style, notes)
    journal.spine_title, journal.spine_show_year = "none", False
    assert spine_text(journal, issue) == "Vol. 1, No. 1"
    journal.spine_title = "full"
    spine, notes = spine_pdf(journal, issue, 210, 8, tmp_path / "spine")
    assert not notes
    with pikepdf.open(spine) as pdf:
        box = [float(v) for v in pdf.pages[0].mediabox]
        assert round(box[2] / 2.8346) == 8 and round(box[3] / 2.8346) == 210
    import pdfplumber
    with pdfplumber.open(spine) as pdf:
        assert pdf.pages[0].chars, "the Malayalam title is on the spine"
