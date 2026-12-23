"""0.13: logo shape and colour, ISSN checks, labels, paper GSM and cover sheet, style sets,
new issues keeping the previous settings, contents styles, and submissions kept in step with issues."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from issuebuilder.settings.load_save import JournalFolder
from issuebuilder.settings.models import Article, Author, IssueSettings, JournalSettings


@pytest.fixture()
def journal(tmp_path, monkeypatch):
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    return JournalFolder.create(tmp_path / "journal")


def _add_article(issue_folder, title, authors, subtitle=""):
    settings = issue_folder.load()
    article = Article(id=issue_folder.new_article_id(settings), title=title, subtitle=subtitle,
                      authors=[Author(name=n) for n in authors])
    (issue_folder.articles_dir / article.id).mkdir(parents=True, exist_ok=True)
    issue_folder.save_article(article)
    settings.article_order.append(article.id)
    issue_folder.save(settings)
    return article


# --------------------------------------------------------------------------- logo

def _black_logo(path: Path) -> Path:
    image = Image.new("RGB", (200, 200), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((30, 30, 170, 170), outline="black", width=12)
    draw.rectangle((90, 60, 110, 140), fill="black")
    image.save(path)
    return path


def test_logo_background_removed_and_recoloured(tmp_path):
    from issuebuilder.logo import prepare

    logo = _black_logo(tmp_path / "logo.jpg")
    out = Image.open(prepare(logo, "original", False, "#FFFFFF", tmp_path / "cache")).convert("RGBA")
    assert out.getpixel((2, 2))[3] == 0                 # the white square is gone
    middle = (out.width // 2, out.height // 2)          # inside the filled bar (the result is cropped)
    assert out.getpixel(middle)[3] > 200 and out.getpixel(middle)[0] < 60   # the emblem stays
    red = Image.open(prepare(logo, "#C62828", False, "#FFFFFF", tmp_path / "cache")).convert("RGBA")
    r, g, b, a = red.getpixel((red.width // 2, red.height // 2))
    assert a > 200 and r > 150 and g < 80
    dark = Image.open(prepare(logo, "auto", True, "#1F3A5F", tmp_path / "cache")).convert("RGBA")
    assert dark.getpixel((dark.width // 2, dark.height // 2))[0] > 200     # white on a dark background


# --------------------------------------------------------------------------- ISSN, addresses, labels

def test_issn_check_digit_and_labels():
    from issuebuilder.settings import issn

    assert issn.problem("0317-8471") == ""
    assert issn.problem("1245-4521")                    # wrong check digit
    assert issn.normalise("e-ISSN 03178471") == "0317-8471"
    j = JournalSettings(print_issn="0317-8471", e_issn="2049-3630")
    assert issn.issn_line(j) == "p-ISSN 0317-8471   e-ISSN 2049-3630"
    assert issn.portal_url("0317 8471").endswith("/0317-8471")
    assert "ac.in" in issn.address_problem("web", "www.kalamandalam.ac.an")
    assert issn.address_problem("email", "office@kalamandalam.ac.in") == ""


def test_labels_follow_the_issue_language():
    from issuebuilder.settings import labels

    j = JournalSettings(labels_ml={"contents": "ഉള്ളടക്കം", "volume": "വാല്യം"})
    issue = IssueSettings(volume=4, number=2, month="March", year=2027)
    assert labels.label("contents", j, issue) == "Contents"          # automatic, English articles
    issue.language = "ml"
    assert labels.label("contents", j, issue) == "ഉള്ളടക്കം"
    assert labels.label("editorial_board", j, issue) == "പത്രാധിപസമിതി"    # never saved: suggested wording
    j.labels_ml["editorial_board"] = ""
    assert labels.label("editorial_board", j, issue) == "Editorial Board"   # cleared line prints in English
    assert labels.month("November", j, issue) == "നവംബർ"
    assert labels.issue_line(j, issue).startswith("വാല്യം 4")
    issue.language = "mixed"
    assert labels.label("contents", j, issue) == "Contents / ഉള്ളടക്കം"
    assert labels.label("volume", j, issue) == "Volume"              # only headings are doubled


# --------------------------------------------------------------------------- paper and cover sheet

def test_gsm_thickness_and_cover_sheet():
    from issuebuilder.cover.spine import wrap_size
    from issuebuilder.cover.wrap import cover_sheet, journal_thickness, physical

    issue = IssueSettings()
    issue.layout.page_size = "A5"
    thin = journal_thickness(issue, 96)
    issue.printing.paper_gsm = 100
    thick = journal_thickness(issue, 96)
    assert thick["block_mm"] > thin["block_mm"] and thick["spine_mm"] > thin["spine_mm"]
    issue.printing.measured_stack_mm = 7.5
    assert journal_thickness(issue, 96)["block_mm"] == 7.5        # a measured stack still wins
    issue.printing.measured_stack_mm = 0
    wrap = wrap_size("A5", 96, physical(issue), trimmed=True)
    assert cover_sheet(wrap, issue)[0] == "A3"
    issue.layout.page_size = "A4"
    wrap = wrap_size("A4", 96, physical(issue), trimmed=True)
    assert cover_sheet(wrap, issue)[0] == "SRA3"                  # an A4 wrap needs the larger sheet
    issue.export.cover_sheet = "A3"
    assert cover_sheet(wrap, issue) is None


# --------------------------------------------------------------------------- style sets, new issues

def test_six_style_sets_change_only_the_look():
    from issuebuilder.settings.templates import TEMPLATES, apply_template

    assert len(TEMPLATES) == 6
    for key in TEMPLATES:
        j = JournalSettings(title="Kalamandalam Journal", print_issn="0317-8471")
        issue = IssueSettings()
        issue.layout.cite_mla = True
        issue.layout.show_doi = False
        apply_template(key, j, issue, keep_details=True)
        assert (j.title, j.print_issn) == ("Kalamandalam Journal", "0317-8471")
        assert j.style_set == key and j.cover_style == TEMPLATES[key].cover_style
        assert issue.layout.cite_mla and not issue.layout.show_doi
        assert issue.layout.contents_style == TEMPLATES[key].look["contents_style"]


def test_new_issue_keeps_previous_settings(journal):
    first = journal.create_issue(1, 1, "January", 2027)
    s = first.load()
    s.layout.first_page_design = "boxed"
    s.layout.contents_style = "dash"
    s.printing.paper_gsm = 85
    s.printing.measured_stack_mm = 6.0
    s.cover.front_image = "cover.jpg"
    s.cover.spine_text = "Vol 1 No 1"
    s.export.cover_sheet = "SRA3"
    (first.assets / "cover.jpg").write_bytes(b"jpeg")
    first.save(s)
    second = journal.create_issue(1, 2, "July", 2027).load()
    assert second.layout.first_page_design == "boxed" and second.layout.contents_style == "dash"
    assert second.printing.paper_gsm == 85 and second.printing.measured_stack_mm == 0
    assert second.export.cover_sheet == "SRA3" and second.cover.spine_text == ""
    assert (journal.issues_dir / "vol1-issue2" / "assets" / "cover.jpg").is_file()
    assert (second.month, second.number) == ("July", 2)


# --------------------------------------------------------------------------- contents styles

@pytest.mark.parametrize("style", ["dots", "right", "number_first", "line", "dash"])
def test_contents_styles(tmp_path, style):
    from issuebuilder.builder import front_matter as fm

    issue = IssueSettings()
    issue.layout.contents_style = style
    entries = [fm.ContentsEntry(article_id="a01", title="On Performance", page="7", authors="A. Rao", kind="Research article")]
    page = fm.contents_page(JournalSettings(), issue, issue.layout, entries)
    text = "\n".join(p.text for p in page.doc.paragraphs)
    assert "On Performance" in text and "7" in text
    if style == "dash":
        assert "On Performance  –  7" in text
    if style == "number_first":
        assert "7\tOn Performance" in text


# --------------------------------------------------------------------------- analyser

def test_address_is_not_an_author():
    from issuebuilder.analyzer.blocks import split_names
    from issuebuilder.analyzer.rules import looks_like_name

    assert split_names("Dr. Anitha K. Rao, Address: Vallathol Nagar, Cheruthuruthy, Thrissur") == \
        [("Anitha K. Rao", "")]
    assert not looks_like_name("Vallathol Nagar, Cheruthuruthy, Thrissur, Kerala 679531")
    assert looks_like_name("Priya Nair, Rahul Menon")


# --------------------------------------------------------------------------- submissions and issues

def test_issue_articles_get_submission_records(journal):
    from issuebuilder.editorial import Editorial
    from issuebuilder.editorial_sync import mark_published, sync_issue

    issue = journal.create_issue(1, 1, "January", 2027)
    a1 = _add_article(issue, "Rhythm and Memory", ["Priya Nair", "Rahul Menon"], subtitle="A Study")
    _add_article(issue, "Teaching Lineages", ["Anitha K. Rao"])
    assert sync_issue(journal, issue) == 2
    register = Editorial(journal).load()
    assert [s.status for s in register.submissions] == ["In issue", "In issue"]
    first = next(s for s in register.submissions if s.article_id == a1.id)
    assert first.title == "Rhythm and Memory: A Study" and first.authors == "Priya Nair, Rahul Menon"
    assert sync_issue(journal, issue) == 0               # nothing new the second time

    mark_published(journal, issue, "2027-01-31")
    register = Editorial(journal).load()
    assert all(s.status == "Published" and s.published == "2027-01-31" for s in register.submissions)

    settings = issue.load()
    settings.article_order.remove(a1.id)                 # removed from the issue
    issue.save(settings)
    sync_issue(journal, issue)
    first = next(s for s in Editorial(journal).load().submissions if s.title.startswith("Rhythm"))
    assert first.status == "Accepted" and not first.article_id


def test_corrections_go_both_ways(journal):
    from issuebuilder.editorial import Editorial
    from issuebuilder.editorial_sync import article_saved, submission_saved, sync_issue

    issue = journal.create_issue(1, 1, "January", 2027)
    article = _add_article(issue, "On Performance", ["A Rao", "B Nair"])
    article.authors[0].orcid = "0000-0002-1825-0097"
    issue.save_article(article)
    sync_issue(journal, issue)
    editorial = Editorial(journal)
    register = editorial.load()
    sub = register.submissions[0]
    # Corrected in Submissions: the article follows, ORCID kept.
    sub.title = "On Performance Practice"
    sub.authors = "A. K. Rao, B. Nair, C. Menon"
    editorial.save(register)
    assert submission_saved(journal, sub)
    stored = issue.load_article(article.id)
    assert stored.title == "On Performance Practice"
    assert [a.name for a in stored.authors] == ["A. K. Rao", "B. Nair", "C. Menon"]
    assert stored.authors[0].orcid == "0000-0002-1825-0097"
    # Corrected on the Issue screen: the record follows.
    stored.title = "On Performance Practices"
    issue.save_article(stored)
    article_saved(journal, issue, stored)
    assert Editorial(journal).load().submissions[0].title == "On Performance Practices"
