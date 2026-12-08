"""Submissions, publishing files, backups, history, Malayalam rules and statistics (0.11)."""

from __future__ import annotations

import json
from xml.etree import ElementTree as ET

import pikepdf
import pytest

from issuebuilder.analyzer import rules
from issuebuilder.settings.load_save import JournalFolder, safe_name
from issuebuilder.settings.models import Article, Author, Block, IssueSettings, JournalSettings


@pytest.fixture()
def journal(tmp_path, monkeypatch):
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    return JournalFolder.create(tmp_path / "journal")


def _articles() -> list[Article]:
    ml = Article(id="a1", title="കഥകളിയിലെ മുദ്രകൾ", abstract="ഈ പഠനം മുദ്രകളെക്കുറിച്ചാണ് & <x>",
                 keywords=["കഥകളി"], doi="10.5281/zenodo.1",
                 authors=[Author(name="Dr. Radhika Menon", orcid="0000-0002-1825-0097",
                                 affiliation="Kerala Kalamandalam", email="r@example.org", corresponding=True)],
                 blocks=[Block(text="ആമുഖം", label="heading1"), Block(text="ഖണ്ഡിക", label="body"),
                         Block(text="Nair, K. (2001). Book.", label="references")],
                 start_page=1, end_page=14)
    en = Article(id="a2", title="On Rasa {theory} 50%", authors=[Author(name="Priya Nair")], start_page=15,
                 end_page=20)
    return [ml, en]


def test_publishing_files(tmp_path):
    from issuebuilder.outputs import metadata

    pdf = tmp_path / "a1.pdf"
    pdf.write_bytes(b"%PDF-1.4\n")
    files, notes = metadata.publishing_files(_articles(), JournalSettings(), IssueSettings(), tmp_path / "pub",
                                             {"a1": pdf})
    names = {f.name for f in files}
    assert {"vol1-issue1_articles.csv", "vol1-issue1_citations.ris", "vol1-issue1_citations.bib",
            "vol1-issue1_doaj.xml"} <= names
    for f in files:
        if f.suffix == ".xml":
            ET.parse(f)                      # well-formed
    zenodo = json.loads((tmp_path / "pub/zenodo/01_Menon/metadata.json").read_text(encoding="utf-8"))["metadata"]
    assert zenodo["language"] == "mal" and zenodo["creators"][0]["name"] == "Menon, Radhika"
    assert zenodo["creators"][0]["orcid"] == "0000-0002-1825-0097" and zenodo["journal_pages"] == "1-14"
    assert (tmp_path / "pub/zenodo/01_Menon/a1.pdf").is_file()
    bib = (tmp_path / "pub/vol1-issue1_citations.bib").read_text(encoding="utf-8")
    assert r"\{theory\} 50\%" in bib and "pages = {1--14}" in bib
    assert any("no DOI" in n for n in notes)


def test_backups_pen_drive_and_restore(journal, tmp_path):
    from issuebuilder import safety

    settings = safety.BackupSettings(pen_drive=str(tmp_path / "pen"), keep=3)
    for _ in range(5):
        target, notes = safety.make_backup(journal, "manual", settings, "admin")
    assert len(safety.list_backups(journal, settings)) == 3
    skipped, skip_notes = safety.make_backup(journal, "on-close", settings, "admin")
    assert skipped is None and "Nothing has changed" in skip_notes[0]
    assert "not plugged in" in notes[0] and settings.pending_pen_drive
    (tmp_path / "pen").mkdir()
    output = journal.root / "issues" / "x" / "output"
    output.mkdir(parents=True)
    (output / "issue.pdf").write_bytes(b"%PDF")             # a change, and a published PDF to keep
    work = journal.root / "issues" / "x" / "work" / "a01"
    work.mkdir(parents=True)
    (work / "clean.docx").write_bytes(b"docx")               # the article's working copy is kept
    (work / "article.pdf").write_bytes(b"%PDF")              # rebuildable, left out
    target, notes = safety.make_backup(journal, "on-close", settings, "admin")
    import zipfile
    names = zipfile.ZipFile(target).namelist()
    assert "issues/x/output/issue.pdf" in names and "issues/x/work/a01/clean.docx" in names
    assert "issues/x/work/a01/article.pdf" not in names
    assert "pen drive" in notes[0] and len(list((tmp_path / "pen").glob("*.zip"))) == 3
    assert not settings.pending_pen_drive
    with pytest.raises(FileExistsError):
        safety.restore_backup(target, journal.root)          # never over a journal
    restored = safety.restore_backup(target, tmp_path / "restored")
    assert (restored / "journal.json").is_file()
    assert safety.read_log(journal)[0]["action"] == "Backup"


def test_article_history(journal):
    from issuebuilder import safety

    issue = journal.create_issue(1, 1, "January", 2027)
    article = Article(id="a01", title="First")
    issue.save_article(article)
    issue.save_article(article)                      # unchanged: no history
    path = issue.article_file("a01")
    assert not safety.article_versions(path)
    article.title = "Second"
    issue.save_article(article)
    versions = safety.article_versions(path)
    assert len(versions) == 1
    safety.restore_version(path, versions[0])
    assert issue.load_article("a01").title == "First"


def test_malayalam_markers_and_names():
    assert rules.ABSTRACT_START.match("സംഗ്രഹം: ഈ പഠനം")
    assert rules.KEYWORDS_START.match("താക്കോൽ വാക്കുകൾ: കഥകളി")
    assert rules.REFERENCES_HEADING.match("ഗ്രന്ഥസൂചി")
    assert not rules.ABSTRACT_START.match("സംഗ്രഹംകൂടി ഒന്ന്")
    assert rules.looks_like_name("ഡോ. രാധിക മേനോൻ")
    assert rules.INSTITUTION_WORDS.search("കേരള സർവകലാശാല")
    assert safe_name("മേനോൻ") == "മേനോൻ"


def test_blind_copy(tmp_path):
    from docx import Document

    from issuebuilder.editorial import blind_copy

    source = tmp_path / "m.docx"
    doc = Document()
    doc.add_paragraph("A Study of Rasa").runs[0].font.size = 200000
    doc.add_paragraph("Priya Nair")
    doc.add_paragraph("Department of English, University of Kerala")
    doc.add_paragraph("priya@example.org")
    doc.add_paragraph("Abstract: This study reads rasa theory.")
    doc.add_paragraph("As Nair (2019) argued earlier, rasa is central. " * 5)
    doc.core_properties.author = "Priya Nair"
    doc.save(source)
    target = tmp_path / "blind.docx"
    blind_copy(source, target, ["Priya Nair"])
    text = "\n".join(p.text for p in Document(str(target)).paragraphs)
    assert "Priya" not in text and "Nair" not in text and "University" not in text and "[Author]" in text
    assert Document(str(target)).core_properties.author == ""


def test_landscape_page_is_turned(tmp_path):
    from issuebuilder.pdfops import merge
    from issuebuilder.pdfops.pages import mm

    wide = pikepdf.Pdf.new()
    wide.add_blank_page(page_size=(mm(210), mm(148)))
    wide.save(tmp_path / "wide.pdf")
    out, sources = merge.assemble([(tmp_path / "wide.pdf", 0)], 148, 210)
    box = [float(v) for v in out.pages[0].mediabox]
    assert box[2] < box[3], "the landscape page sits turned on a portrait page"
    sources.close()


def test_statistics_and_author_index(journal, tmp_path):
    from issuebuilder import statistics
    from issuebuilder.editorial import Editorial

    issue = journal.create_issue(1, 1, "January", 2027)
    settings = issue.load()
    for article in _articles():
        settings.article_order.append(article.id)
        issue.save_article(article)
    issue.save(settings)
    editorial = Editorial(journal)
    register = editorial.load()
    sub = editorial.add_submission(register, None, title="X")
    sub.received, sub.status, sub.decision_date = "2027-01-01", "Accepted", "2027-02-01"
    editorial.save(register)
    rows = dict(statistics.collect(journal).rows())
    assert rows["Articles published"] == "2" and rows["Acceptance rate"] == "100%"
    assert rows["Median days, submission to decision"] == "31"
    people = statistics.author_database(journal)
    assert [p.name for p in people] == ["Dr. Radhika Menon", "Priya Nair"]
    assert statistics.volume_author_index(journal, 1, tmp_path / "index.docx").is_file()


def test_pdf_language_and_pdfa_fallbacks(tmp_path):
    from issuebuilder.pdfops import bookmarks
    from issuebuilder.tools import ghostscript

    pdf = pikepdf.Pdf.new()
    pdf.add_blank_page()
    bookmarks.set_metadata(pdf, "കഥകളി പഠനം", "A", "S", "K")
    assert str(pdf.Root.Lang) == "ml-IN" and bool(pdf.Root.ViewerPreferences.DisplayDocTitle)
    profile = ghostscript._generated_srgb()
    assert profile is not None and profile.stat().st_size > 100


def test_letters(journal, tmp_path):
    from issuebuilder.editorial import Editorial
    from issuebuilder.letters import KINDS, make_letter

    editorial = Editorial(journal)
    register = editorial.load()
    sub = editorial.add_submission(register, None, title="കഥകളി", authors="രാധിക")
    reviewer = editorial.add_reviewer(register, "Dr. Reviewer")
    editorial.send_for_review(sub, reviewer)
    for kind in KINDS:
        if kind == "certificate":
            continue
        files = make_letter(kind, JournalSettings(), None, tmp_path, submission=sub, reviewer=reviewer, pdf=False)
        assert files[0].suffix == ".docx" and files[0].is_file()
    article = _articles()[0]
    files = make_letter("certificate", JournalSettings(), None, tmp_path, article=article, issue=IssueSettings(),
                        pdf=False)
    assert files[0].is_file()
