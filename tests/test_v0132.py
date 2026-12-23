"""0.13.2: problems found by working through the program like a user."""

from __future__ import annotations

import pytest

from issuebuilder.settings.load_save import JournalFolder
from issuebuilder.settings.models import Article, Author, Block


@pytest.fixture()
def journal(tmp_path, monkeypatch):
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    return JournalFolder.create(tmp_path / "journal")


def _put(issue, article, original=None):
    settings = issue.load()
    (issue.articles_dir / article.id).mkdir(parents=True, exist_ok=True)
    if original is not None:
        (issue.path / "originals").mkdir(exist_ok=True)
        (issue.path / article.source_file).write_bytes(original)
    issue.save_article(article)
    settings.article_order.append(article.id)
    issue.save(settings)


def test_background_page_count_keeps_a_correction(journal):
    """A page count saved by background work must not bring back an older copy of the article."""
    issue = journal.create_issue(1, 1, "January", 2027)
    article = Article(id="a01", title="Old", blocks=[Block(i=0, text="Rahul Menon", label="author")])
    _put(issue, article)
    stale = issue.load_article("a01")               # what a preview job loaded earlier
    fresh = issue.load_article("a01")
    fresh.blocks[0].text = "Rahul K. Menon"          # the person's correction, saved meanwhile
    issue.save_article(fresh)
    issue.update_article(stale.id, page_count=7)    # the job finishes
    stored = issue.load_article("a01")
    assert stored.page_count == 7 and stored.blocks[0].text == "Rahul K. Menon"


def test_malayalam_names_keep_initials_and_lose_honorifics():
    from issuebuilder.analyzer.blocks import split_names

    assert split_names("ഡോ. ഷിനോജ് പി.വി.") == [("ഷിനോജ് പി.വി.", "")]
    assert split_names("Dr. A. K. Rao") == [("A. K. Rao", "")]
    assert split_names("Rahul K. Menon.") == [("Rahul K. Menon", "")]


def test_same_name_written_differently_is_not_a_change():
    from issuebuilder.article_sync import details_to_blocks, name_key

    assert name_key("ഡോ. ഷിനോജ് പി.വി.") == name_key("ഷിനോജ് പി.വി")
    article = Article(id="a01", source_kind="word", title="T", authors=[Author(name="ഡോ. ഷിനോജ് പി.വി.")],
                      blocks=[Block(i=0, text="T", label="title"),
                              Block(i=1, text="ഡോ. ഷിനോജ് പി.വി.", label="author")])
    assert not details_to_blocks(article)
    assert article.blocks[1].text == "ഡോ. ഷിനോജ് പി.വി."      # no doubled full stop


def test_address_label_left_out_of_affiliation():
    from issuebuilder.analyzer.blocks import fill_details

    article = Article(id="a01", blocks=[
        Block(i=0, text="A Title", label="title"),
        Block(i=1, text="Meera Krishnan1", label="author"),
        Block(i=2, text="1 Kerala Kalamandalam, Address: Vallathol Nagar, Thrissur", label="institution")])
    fill_details(article)
    assert article.authors[0].affiliation == "Kerala Kalamandalam, Vallathol Nagar, Thrissur"


def test_one_issn_is_enough(journal):
    from issuebuilder.checks.validation import _check_journal

    j = journal.load_journal()
    j.print_issn, j.e_issn = "0317-8471", ""
    assert not [f for f in _check_journal(j) if "ISSN" in f.message]
    j.print_issn = ""
    assert not [f for f in _check_journal(j) if "ISSN" in f.message]    # no ISSN received yet: no message
    j.issn_known = True
    assert [f.level for f in _check_journal(j) if "ISSN" in f.message] == ["warning"]


def test_masthead_lists_members_once_under_the_heading(journal):
    from issuebuilder.builder.front_matter import masthead_page
    from issuebuilder.settings.models import BoardMember, IssueSettings

    j = journal.load_journal()
    j.editor_in_chief = "Dr. Shinoj P.V."
    j.board = [BoardMember(name="Dr. A. Kumar", role="Editor", institution="Kerala Kalamandalam")]
    issue = IssueSettings()
    text = [p.text for p in masthead_page(j, issue.layout, issue).doc.paragraphs]
    assert text.count("Editorial Board") == 1 and "Members" in text


def test_malayalam_heading_text_is_bold(journal):
    from issuebuilder.builder.front_matter import Page
    from issuebuilder.settings.models import IssueSettings

    page = Page(IssueSettings().layout)
    p = page.para()
    run = page.run(p, "ഉള്ളടക്കം", 14, bold=True)
    assert run._element.rPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}bCs") is not None


def test_register_keeps_the_manuscript_of_a_direct_article(journal):
    from issuebuilder.editorial import Editorial
    from issuebuilder.editorial_sync import sync_issue

    issue = journal.create_issue(1, 1, "January", 2027)
    _put(issue, Article(id="a01", title="Invited paper", source_file="originals/a01_paper.docx"), b"docx")
    sync_issue(journal, issue)
    sub = Editorial(journal).load().submissions[0]
    assert sub.files and Editorial(journal).latest_file(sub).read_bytes() == b"docx"


def test_sample_cover_picture_is_named_in_the_checks(journal):
    from issuebuilder.checks.validation import _check_issue

    issue = journal.create_issue(1, 1, "January", 2027)
    s = issue.load()
    s.cover.front_image = "cover_classic.jpg"
    (issue.assets / "cover_classic.jpg").write_bytes(b"x")
    findings = _check_issue(s, [], issue)
    assert any("sample picture" in f.message for f in findings)


def test_bundled_fonts_cover_sanskrit_diacritics_and_devanagari():
    """English and roman Sanskrit (IAST / ISO 15919) diacritics, and Devanagari, have bundled glyphs."""
    from pathlib import Path

    TTFont = pytest.importorskip("fontTools.ttLib").TTFont
    fonts = Path(__file__).parents[1] / "fonts"
    marks = "āīūṛṝḷḹṃṁḥṅñṭḍṇśṣēōĀĪŪṚṜḶṂḤṄÑṬḌṆŚṢĒŌ\u0304\u0323\u0325\u0307\u0331"
    for name in ("LiberationSerif-Regular", "LiberationSerif-Bold", "LiberationSerif-Italic",
                 "LiberationSans-Regular", "LiberationSans-Bold"):
        cmap = TTFont(fonts / f"{name}.ttf").getBestCmap()
        assert not [c for c in marks if ord(c) not in cmap], name
    cmap = TTFont(fonts / "NotoSerifDevanagari-Regular.ttf").getBestCmap()
    assert all(ord(c) in cmap for c in "धर्मक्षेत्रे कुरुक्षेत्रे ॐ।॥")
