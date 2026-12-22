"""0.13.1: corrections kept in step (details, Word working copy, register), final export, labels, new journals."""

from __future__ import annotations

import pytest

from issuebuilder.settings.load_save import JournalFolder
from issuebuilder.settings.models import Article, Author, Block


@pytest.fixture()
def journal(tmp_path, monkeypatch):
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    return JournalFolder.create(tmp_path / "journal")


def _article(**extra) -> Article:
    data = dict(id="a01", source_kind="word", title="On Performance", subtitle="",
                authors=[Author(name="Priya Nair", orcid="0000-0002-1825-0097"), Author(name="Rahul Menon")],
                blocks=[Block(i=0, text="On  Performance", label="title"),
                        Block(i=1, text="Priya Nair1*, Rahul Menon2", label="author"),
                        Block(i=2, text="1 Kerala Kalamandalam", label="institution"),
                        Block(i=3, text="Body text.", label="body")])
    data.update(extra)
    return Article(**data)


def test_details_go_into_the_working_copy():
    from issuebuilder.article_sync import details_to_blocks, differ

    article = _article()
    assert not differ(article)
    article.title = "On Performance Practice"
    article.authors[1].name = "R. K. Menon"
    article.authors.append(Author(name="Anu Das"))
    assert details_to_blocks(article)
    assert article.blocks[0].text == "On Performance Practice"
    assert article.blocks[1].text == "Priya Nair1*, R. K. Menon2, Anu Das"      # markers kept
    article.authors = article.authors[:1]
    details_to_blocks(article)
    assert article.blocks[1].text == "Priya Nair1*"
    assert article.blocks[3].text == "Body text."                               # nothing else touched


def test_subtitle_without_its_own_paragraph():
    from issuebuilder.article_sync import blocks_to_details, details_to_blocks

    article = _article(subtitle="")
    article.subtitle = "A Study"
    details_to_blocks(article)
    assert article.blocks[0].text == "On Performance: A Study"
    assert not blocks_to_details(article)                    # the split title/subtitle is kept
    assert (article.title, article.subtitle) == ("On Performance", "A Study")


def test_paragraph_corrections_reach_the_details():
    from issuebuilder.article_sync import blocks_to_details

    article = _article()
    article.blocks[0].text = "On Performance and Memory"
    article.blocks[1].text = "Priya K. Nair1*, Joby Thomas2"
    assert blocks_to_details(article)
    assert article.title == "On Performance and Memory"
    assert [(a.name, a.orcid) for a in article.authors] == [("Priya K. Nair", "0000-0002-1825-0097"),
                                                           ("Joby Thomas", "")]


def test_pdf_articles_without_text_are_left_alone():
    from issuebuilder.article_sync import details_to_blocks

    article = _article(source_kind="pdf", extracted_file="")
    article.title = "Changed"
    assert not details_to_blocks(article)


def test_corrected_title_prints_on_the_page(tmp_path):
    """apply_reviewed_blocks writes the corrected paragraph text into the working copy only."""
    from docx import Document

    from issuebuilder.article_sync import details_to_blocks
    from issuebuilder.builder.word_layout import apply_reviewed_blocks

    document = Document()
    for text in ("On Performance", "Priya Nair1*, Rahul Menon2", "1 Kerala Kalamandalam", "Body text."):
        document.add_paragraph(text)
    article = _article()
    article.blocks[0].text = "On Performance"
    article.title = "On Performance Practice"
    details_to_blocks(article)
    apply_reviewed_blocks(document, article)
    assert document.paragraphs[0].text == "On Performance Practice"


def test_submission_correction_reaches_the_word_text(journal):
    from issuebuilder.editorial import Editorial
    from issuebuilder.editorial_sync import submission_saved, sync_issue

    issue = journal.create_issue(1, 1, "January", 2027)
    settings = issue.load()
    article = _article()
    (issue.articles_dir / article.id).mkdir(parents=True, exist_ok=True)
    issue.save_article(article)
    settings.article_order.append(article.id)
    issue.save(settings)
    sync_issue(journal, issue)
    editorial = Editorial(journal)
    register = editorial.load()
    sub = register.submissions[0]
    sub.authors = "Priya Nair, Rahul K. Menon"
    editorial.save(register)
    assert submission_saved(journal, sub)
    assert issue.load_article(article.id).blocks[1].text == "Priya Nair1*, Rahul K. Menon2"


def test_only_a_final_export_marks_published(journal):
    from issuebuilder.editorial import Editorial
    from issuebuilder.editorial_sync import sync_issue
    from issuebuilder.outputs import export as export_module

    issue = journal.create_issue(1, 1, "January", 2027)
    settings = issue.load()
    article = _article()
    (issue.articles_dir / article.id).mkdir(parents=True, exist_ok=True)
    issue.save_article(article)
    settings.article_order.append(article.id)
    issue.save(settings)
    sync_issue(journal, issue)
    assert settings.export.final_export is False
    source = open(export_module.__file__, encoding="utf-8").read()
    assert 'getattr(options, "final_export", False) and not options.proof_watermark' in source
    assert Editorial(journal).load().submissions[0].status == "In issue"


def test_new_journal_and_issue_defaults(journal):
    j = journal.load_journal()
    assert j.cover_style == "classic", "a new journal starts with a current cover design"
    first = journal.create_issue(1, 1, "January", 2027)
    s = first.load()
    s.export.final_export = True
    first.save(s)
    assert journal.create_issue(1, 2, "July", 2027).load().export.final_export is False


def test_labels_table_covers_the_printed_headings():
    from issuebuilder.settings import labels
    from issuebuilder.settings.models import IssueSettings, JournalSettings

    for key in ("publisher", "contact", "peer_review", "copyright", "licence", "author_index"):
        assert key in labels.LABELS
    for unused in ("abstract", "keywords", "pages"):
        assert unused not in labels.LABELS
    j = JournalSettings(labels_ml={"publisher": "പ്രസാധകർ"})
    issue = IssueSettings(language="ml")
    assert labels.label("publisher", j, issue) == "പ്രസാധകർ"
