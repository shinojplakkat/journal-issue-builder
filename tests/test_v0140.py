"""0.14.0: scripts, ISSN before and after it is received, Malayalam wording, captions and tables,
faster cover preview, spine styles."""

import io

from docx import Document
from docx.oxml.ns import qn
from docx.shared import Mm
from PIL import Image

from issuebuilder.builder.word_layout import caption_label, style_captions, style_tables
from issuebuilder.settings.models import LayoutSettings, months_between_issues


def _sample_document():
    d = Document()
    d.add_paragraph("Introduction " * 30)
    buf = io.BytesIO()
    Image.new("RGB", (40, 25), (120, 160, 200)).save(buf, "PNG")
    buf.seek(0)
    d.add_paragraph().add_run().add_picture(buf, width=Mm(60))
    d.add_paragraph("Figure 1: Kathakali performer in costume.")
    d.add_paragraph("Table 2 shows the results of the survey, discussed below.")
    d.add_paragraph("Table 1. Students by year")
    table = d.add_table(rows=3, cols=2)
    for r in range(3):
        table.cell(r, 0).text, table.cell(r, 1).text = ("Year", "Students") if r == 0 else (str(2020 + r), "40")
    d.add_paragraph("പട്ടിക 3 – വിദ്യാർത്ഥികളുടെ എണ്ണം")
    d.add_paragraph("चित्र 2: नाट्यशास्त्र")
    return d


def test_caption_words_in_three_languages():
    assert caption_label("Figure 1: x") == "Figure 1"
    assert caption_label("Fig. 3 A dancer") == "Fig. 3"
    assert caption_label("Plate IV. Mural") == "Plate IV"
    assert caption_label("പട്ടിക 3 – x") == "പട്ടിക 3"
    assert caption_label("चित्र २: x") == "चित्र २"
    assert caption_label("Tablet computers are common") == ""
    assert caption_label("Figures show the trend") == ""


def test_captions_are_styled_and_kept_with_their_object():
    d = _sample_document()
    layout = LayoutSettings.for_page_size("A5")
    assert style_tables(d, layout) == 1
    style_captions(d, layout)
    paragraphs = {p.text[:9]: p for p in d.paragraphs}
    picture = d.paragraphs[1]
    assert picture.paragraph_format.keep_with_next                 # picture stays with the caption below
    figure = paragraphs["Figure 1:"]
    assert [(r.text, r.font.bold) for r in figure.runs][0] == ("Figure 1", True)
    assert paragraphs["Table 1. "].paragraph_format.keep_with_next  # caption above its table
    assert not paragraphs["Table 2 s"].runs[0].font.bold            # a sentence, not a caption
    table = d.tables[0]._tbl
    header = table.findall(qn("w:tr"))[0]
    assert header.find(qn("w:trPr")).find(qn("w:tblHeader")) is not None
    assert header.find(qn("w:tc")).find(qn("w:tcPr")).find(qn("w:shd")) is not None


def test_tables_can_stay_as_submitted():
    d = _sample_document()
    layout = LayoutSettings.for_page_size("A5")
    layout.table_style = "keep"
    assert style_tables(d, layout) == 0


def test_bi_monthly_frequency_is_understood():
    assert months_between_issues("Bi-monthly") == 2
    assert months_between_issues("Half-yearly") == 6
    assert months_between_issues("Quarterly ") == 3


def test_re_export_button_on_past_issues(qtbot=None):
    from issuebuilder.gui.screens import past_issues

    assert hasattr(past_issues.PastIssuesScreen, "reexport")


def test_cover_change_reuses_the_inside_pages(tmp_path, monkeypatch):
    import time

    from issuebuilder import preview
    from issuebuilder.settings.load_save import JournalFolder

    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    journal = JournalFolder.create(tmp_path / "journal")
    j = journal.load_journal()
    j.cover_style = "classic"
    journal.save_journal(j)
    issue = journal.create_issue(1, 1, "January", 2027)
    work = tmp_path / "preview"
    first = preview.build_preview(journal, issue, work, width_px=300)
    assert "article_first" in first and "front_cover" in first

    calls = []
    monkeypatch.setattr(preview, "make_plan", lambda *a, **k: calls.append(1))   # must not lay out again
    j = journal.load_journal()
    j.spine_background = "#AA2200"
    j.cover_style = "contemporary"
    journal.save_journal(j)
    time.sleep(0.01)
    again = preview.build_preview(journal, issue, work, width_px=300)
    assert not calls
    assert again["front_cover"] != first["front_cover"]
    assert again["article_first"] == first["article_first"]


def test_spine_follows_the_cover_or_its_own_style():
    from issuebuilder.cover.wrap import spine_colours, spine_shapes, spine_style
    from issuebuilder.settings.models import JournalSettings

    j = JournalSettings(cover_style="heritage")
    assert spine_style(j) == "heritage" and len(spine_shapes(j, 6, 210)) == 4
    j.spine_style = "minimal"
    background, text = spine_colours(j)
    assert background == "#FFFFFF" and text.upper() != "#FFFFFF"     # dark words on a white spine
    assert spine_shapes(j, 6, 210) == []
    j.spine_style, j.spine_background = "contemporary", "#AA2200"
    assert spine_colours(j)[0] == "#AA2200"


def test_design_screen_draws_the_spine_while_typing(tmp_path, monkeypatch):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    from issuebuilder.gui.common import AppState
    from issuebuilder.gui.screens.design import DesignScreen
    from issuebuilder.settings.load_save import JournalFolder

    QApplication.instance() or QApplication([])
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    journal = JournalFolder.create(tmp_path / "journal")
    issue = journal.create_issue(3, 2, "November", 2026)
    state = AppState()
    state.journal, state.issue = journal, issue
    screen = DesignScreen(state)
    screen.load()
    first = screen.spine_sketch.pixmap().toImage()
    screen.spine_own_text.setText("KALAMANDALAM  3 (2)")
    assert screen.spine_sketch.pixmap().toImage() != first
    assert "mm thick" in screen.spine_sketch_note.text()
    screen.spine_style.setCurrentIndex(screen.spine_style.findData("photo"))
    assert journal.load_journal().spine_style == "photo"
