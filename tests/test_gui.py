"""Opens the real program window off-screen and walks through every screen."""

import os

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

from issuebuilder.gui import app as gui  # noqa: E402
from issuebuilder.gui.common import ClickOnlyDoubleSpinBox  # noqa: E402
from issuebuilder.gui.screens.issue import ArticleDialog  # noqa: E402
from issuebuilder.settings.models import Article, Author, Block  # noqa: E402


def design_png() -> bytes:
    import io

    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (60, 80), "white").save(buffer, "PNG")
    return buffer.getvalue()


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_window_and_screens(qapp, tmp_path, monkeypatch):
    # Dialogs would wait for a click; answer them automatically.
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    # The unsaved-changes question must never appear when nothing was changed; if it does, "Stay here" is
    # taken (no button clicked) and the tab checks below fail instead of the test waiting for a click.
    monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
    QSettings("JournalIssueBuilder", "JournalIssueBuilder").setValue("journal_folder", str(tmp_path / "J"))

    window = gui.MainWindow()
    window.show()
    qapp.processEvents()
    titles = [title for title, _screen in window.screens]
    assert [button.text() for button in window.navigation_buttons] == titles
    assert titles == ["Journal", "Submissions", "Issue", "Review", "Design", "Layout", "Cover and print", "Export",
                      "Offprints", "Past issues", "Statistics", "Books"]
    assert window.navigation_buttons[0].isChecked()
    assert window.tabs.count() == len(window.screens)
    assert not hasattr(window, "ribbon"), "the duplicate-button ribbon was removed"
    menus = [action.text().replace("&", "") for action in window.menuBar().actions()]
    assert menus == ["File", "Help"]
    area = qapp.primaryScreen().availableGeometry()
    assert window.height() <= area.height()
    assert "#f3f6fb" in qapp.styleSheet()
    window.start()
    assert window.state.journal is not None
    assert window.state.issue is not None, "a first issue is created on first run"

    # Put one article in by hand (no LibreOffice needed) and visit every screen.
    issue = window.state.issue
    settings = issue.load()
    article = Article(id="a01", source_kind="word", title="A test article", authors=[Author(name="A. Author")],
                      blocks=[Block(i=0, text="A test article", label="title", confidence=0.97),
                              Block(i=1, text="Body text", label="body", confidence=0.4)])
    settings.article_order.append("a01")
    issue.save(settings)
    issue.save_article(article)
    window.state.data_changed.emit()

    for index, button in enumerate(window.navigation_buttons):
        button.click()
        qapp.processEvents()
        assert window.tabs.currentIndex() == index

    # Basic small-screen regression: grab screenshots from each tab.
    window.resize(1200, 740)
    qapp.processEvents()
    shots = tmp_path / "ui_screens"
    shots.mkdir()
    for index, button in enumerate(window.navigation_buttons):
        button.click()
        qapp.processEvents()
        pixmap = window.grab()
        assert not pixmap.isNull()
        pixmap.save(str(shots / f"tab_{index}.png"), "PNG")

    from issuebuilder.gui.common import has_unsaved
    for title in ("Journal", "Issue", "Layout", "Cover and print"):
        assert not has_unsaved(window._screen(title)), f"{title} looks changed right after loading"

    journal_screen = window._screen("Journal")
    journal_screen.load()
    journal_screen.fields["title"].setText("My Test Journal")
    assert has_unsaved(journal_screen)
    journal_screen.fields["print_issn"].setText("1245-4521")          # wrong check digit
    assert journal_screen.warnings["print_issn"].text()
    journal_screen.fields["print_issn"].setText("03178471")
    assert not journal_screen.warnings["print_issn"].text()
    journal_screen.fields["website"].setText("www.kalamandalam.ac.an")
    assert "ac.in" in journal_screen.warnings["website"].text()
    journal_screen.fields["website"].setText("www.kalamandalam.ac.in")
    journal_screen.language.setCurrentIndex(journal_screen.language.findData("bilingual"))
    row = journal_screen.label_keys.index("contents")
    journal_screen.labels_table.item(row, 1).setText("ഉള്ളടക്കം")
    journal_screen.save()
    saved = window.state.journal.load_journal()
    assert saved.title == "My Test Journal" and saved.print_issn == "0317-8471"
    assert saved.labels_ml["contents"] == "ഉള്ളടക്കം" and saved.labels_ml["november"] == "നവംബർ"
    assert saved.language == "bilingual" and saved.issn_known

    issue_screen = window._screen("Issue")
    issue_screen.language.setCurrentIndex(issue_screen.language.findData("mixed"))
    issue_screen.save_issue()
    assert issue.load().language == "mixed"
    from issuebuilder.editorial import Editorial
    records = Editorial(window.state.journal).load().submissions
    assert len(records) == 1 and records[0].status == "In issue", "issue articles are registered"

    review = window._screen("Review")
    review.load()
    assert review.table.rowCount() == 2
    review.label_changed(1, "heading1")
    assert issue.load_article("a01").blocks[1].label == "heading1"

    design = window._screen("Design")
    design.load()
    assert len(design.radios) == 6
    monkeypatch.setattr(design, "update_preview", lambda: None)
    design.radios["heritage"].click()                    # a style tile applies the look at once
    journal = window.state.journal.load_journal()
    assert journal.style_set == "heritage" and journal.title == "My Test Journal"
    assert issue.load().layout.page_size == "A4"
    design.load()
    design.radios["contemporary"].click()
    journal = window.state.journal.load_journal()
    assert journal.design_template == "contemporary" and journal.reference_style == "mla9"
    assert journal.title == "My Test Journal", "a style never changes the journal's details (incl. references)"
    assert issue.load().layout.page_size == "170x240"
    assert issue.load().cover.front_image.startswith("cover_")
    assert not hasattr(design, "keep_details"), "the sample-details option was removed"
    design.load()
    design.columns.setCurrentIndex(design.columns.findData("2"))
    design.save()
    assert issue.load().layout.columns == 2
    # Live choices are saved as they are made.
    design.first_design.setCurrentIndex(design.first_design.findData("boxed"))
    design.authors_placement.setCurrentIndex(design.authors_placement.findData("left_column"))
    design.cite_mla.setChecked(True)
    design.first_show["show_email"].setChecked(False)
    design.logo_first.setChecked(True)
    design.logo_size.setValue(3.5)
    design.cover_style.setCurrentIndex(design.cover_style.findData("heritage"))
    design.cover_parts["front_issn"].setChecked(False)
    design.spine_title.setCurrentIndex(design.spine_title.findData("short"))
    design.spine_logo.setChecked(True)
    design.back_design.setCurrentIndex(design.back_design.findData("contact"))
    design.back_logo.setCurrentIndex(design.back_logo.findData("bottom_center"))
    design.logo_outline.setChecked(False)
    design.logo_colour["spine"].setCurrentIndex(design.logo_colour["spine"].findData("#FFFFFF"))
    design.contents_style.setCurrentIndex(design.contents_style.findData("dash"))
    design.citation_line.setChecked(False)
    design.spine_own_text.setText("JCPA 1(1) 2027")
    design.save(preview=False)
    design.timer.stop()
    assert not issue.load().layout.citation_line and issue.load().cover.spine_text == "JCPA 1(1) 2027"
    layout = issue.load().layout
    assert (layout.first_page_design, layout.authors_placement, layout.cite_mla, layout.show_email) == \
        ("boxed", "left_column", True, False)
    assert layout.page_logo_first_page and layout.page_logo_size_mm == 3.5
    journal = window.state.journal.load_journal()
    assert journal.cover_style == "heritage" and journal.cover_parts["front_issn"] is False
    assert journal.spine_title == "short" and journal.spine_show_logo
    assert (journal.back_design, journal.back_logo_position, journal.logo_outline) == \
        ("contact", "bottom_center", False)
    assert journal.logo_colours == {"spine": "#FFFFFF"} and issue.load().layout.contents_style == "dash"

    layout_screen = window._screen("Layout")
    layout_screen.load()
    layout_screen.preview_images = {"masthead": design_png()}
    layout_screen.part_on["masthead"].setChecked(False)
    layout_screen.preview_element.setCurrentIndex(layout_screen.preview_element.findData("masthead"))
    layout_screen.show_page_preview()
    assert "switched off" in layout_screen.page_note.text()
    assert not layout_screen.page_preview.pixmap().isNull()
    layout_screen.preview_timer.stop()
    layout_screen.sizes["abstract_pt"].setValue(15)
    layout_screen.sizes["footnote_pt"].setValue(5)
    monkeypatch.setattr("issuebuilder.gui.screens.layout.info", lambda *a, **k: None)
    layout_screen.restore_defaults_button.click()
    restored = issue.load().layout
    from issuebuilder.settings.models import LayoutSettings
    defaults = LayoutSettings.for_page_size(restored.page_size)   # the template's page size
    assert restored.abstract_pt == defaults.abstract_pt
    assert restored.footnote_pt == defaults.footnote_pt
    layout_screen.save()
    layout_screen.script_choice.setCurrentIndex(layout_screen.script_choice.findData("Malayalam"))
    layout_screen.script_font_choice.setCurrentText("Manjari")
    layout_screen.map_script_font()
    assert issue.load().layout.script_fonts["Malayalam"] == "Manjari"

    assert "chosen on the Design screen" in layout_screen.design_summary.text()
    layout_screen.load()
    layout_screen.margins["margin_top"].setValue(31)
    assert has_unsaved(layout_screen)
    layout_screen.save()
    assert not has_unsaved(layout_screen) and issue.load().layout.page_size == "170x240"

    cover = window._screen("Cover and print")
    cover.load()
    cover.calculate()
    assert "spine" in cover.result.text().lower()
    assert cover.legacy_group.isHidden(), "older-cover settings are hidden for the current designs"
    from issuebuilder.settings.models import GLUE, STAPLE
    cover.binding.setCurrentIndex(cover.binding.findData(STAPLE))
    assert not cover.cover_sheet.isEnabled()
    cover.binding.setCurrentIndex(cover.binding.findData(GLUE))
    cover.cover_sheet.setCurrentIndex(cover.cover_sheet.findData("SRA3"))
    cover.save()
    assert issue.load().export.cover_sheet == "SRA3"

    export = window._screen("Export")
    export.load()
    assert export.options["complete_cover"].isEnabled()
    assert not export.options["final_export"].isChecked()
    findings = export.run_checks()
    assert isinstance(findings, list)

    dialog = ArticleDialog(window, issue.load_article("a01"), issue, window.state.journal)
    dialog.title.setPlainText("Changed title")
    dialog.landscape.setChecked(True)
    issue.save_article(dialog.apply())
    assert issue.load_article("a01").title == "Changed title"
    assert issue.load_article("a01").landscape_tables
    from issuebuilder.safety import article_versions, read_log
    assert article_versions(issue.article_file("a01")), "the earlier version was kept"

    # Submissions: register, reviewer, review, report, details.
    from issuebuilder.editorial import Editorial
    subs = window._screen("Submissions")
    subs.load()
    editorial = Editorial(window.state.journal)
    sub = editorial.add_submission(subs.register, None, title="A submitted paper", authors="Priya Nair")
    reviewer = editorial.add_reviewer(subs.register, "Dr. Reviewer", expertise="Kathakali")
    editorial.send_for_review(sub, reviewer, days=-1)            # already overdue
    subs.save_register()
    subs.load()
    # The issue's article (In issue) and the new submission; the newest is first.
    assert subs.table.rowCount() == 2 and "overdue" in subs.table.item(0, 5).text()
    subs.table.selectRow(0)
    assert subs.current is not None and subs.current.number == sub.number
    subs.status.setCurrentIndex(subs.status.findData("Accepted"))
    assert subs.decision_date.text(), "the decision date is filled in"
    subs.save_details()
    assert next(s for s in editorial.load().submissions if s.number == sub.number).status == "Accepted"
    # A correction in Submissions reaches the article in the issue.
    linked = next(s for s in editorial.load().submissions if s.article_id == "a01")
    subs.refresh()
    subs.current = subs.by_number(linked.number)
    subs.show_current()
    subs.authors.setText("Corrected Author")
    subs.save_details()
    assert [a.name for a in issue.load_article("a01").authors] == ["Corrected Author"]
    subs.filter.setCurrentIndex(subs.filter.findData("all"))
    subs.table.selectRow(0)
    for index in range(subs.tabs.count()):
        subs.tabs.setCurrentIndex(index)
        qapp.processEvents()

    stats = window._screen("Statistics")
    stats.refresh()
    assert stats.figures.rowCount() > 5
    assert stats.authors.rowCount() >= 1

    from issuebuilder.gui.safety_dialogs import ActivityLogDialog, BackupSettingsDialog, RestoreDialog
    monkeypatch.setenv("ISSUEBUILDER_ACCOUNTS", str(tmp_path / "cfg" / "accounts.json"))
    settings_dialog = BackupSettingsDialog(window, window.state.journal)
    settings_dialog.pen.setText(str(tmp_path / "pen"))          # not plugged in
    settings_dialog.accept()
    assert window.backup_now(quiet=True)
    assert RestoreDialog(window, window.state.journal).listing.count() == 1
    log = ActivityLogDialog(window, window.state.journal)
    assert log.table.rowCount() >= 3
    assert any(e["action"] == "Submission status" for e in read_log(window.state.journal))

    window.close()


def test_login_windows(qapp, tmp_path, monkeypatch):
    from issuebuilder.auth import Accounts
    from issuebuilder.gui import login

    accounts = Accounts.load(tmp_path / "users.json")
    shown = []
    monkeypatch.setattr(login, "show_recovery_code", lambda parent, code: shown.append(code))
    # First run: no default account; the setup creates the person's own administrator.
    setup = login.SetupDialog(accounts)
    setup.user_name.setText("shinoj")
    setup.password.setText("s3cret-pass")
    setup.password_again.setText("s3cret-pass")
    setup.advance()
    assert shown and setup.user is not None and setup.user.is_admin
    setup.new.setChecked(True)
    setup.fields["title"].setText("Kalamandalam Journal")
    setup.board.setPlainText("Dr. A, Editor, Kerala Kalamandalam")
    setup.advance()
    assert setup.journal_choice == "new" and setup.details["title"] == "Kalamandalam Journal"
    from issuebuilder.settings.load_save import JournalFolder
    folder = JournalFolder.create(tmp_path / "J0")
    login.apply_setup_details(folder, setup.details)
    assert folder.load_journal().title == "Kalamandalam Journal" and folder.load_journal().board[0].role == "Editor"

    dialog = login.LoginDialog(accounts)
    assert dialog.name.text() == "shinoj"
    dialog.password.setText("wrong")
    dialog.sign_in()
    assert dialog.user is None and "not correct" in dialog.message.text()
    dialog.password.setText("s3cret-pass")
    dialog.sign_in()
    assert dialog.user is not None and not dialog.user.must_change
    change = login.ChangePasswordDialog(accounts, "shinoj")
    change.first.setText("better-pass")
    change.second.setText("better-pass")
    change.change()
    assert accounts.login("shinoj", "better-pass") is not None
    users = login.UsersDialog(accounts)
    assert users.list.count() == 1

    # Users screen and roles (admin only), and a window for a limited role.
    from issuebuilder.auth import OFFICE_ROLE, VIEWER_ROLE
    accounts.add_user("priya", "secret123", OFFICE_ROLE)
    accounts.add_user("guest", "secret123", VIEWER_ROLE)
    QSettings("JournalIssueBuilder", "JournalIssueBuilder").setValue("journal_folder", str(tmp_path / "J2"))
    admin_window = gui.MainWindow(accounts, accounts.users["shinoj"])
    titles = [t for t, _ in admin_window.screens]
    assert titles[-1] == "Users"
    users_screen = admin_window._screen("Users")
    assert users_screen.users.rowCount() == 3 and users_screen.roles.columnCount() == 4
    admin_window._backed_up_on_close = True
    admin_window.close()
    office = gui.MainWindow(accounts, accounts.users["priya"])
    titles = [t for t, _ in office.screens]
    assert "Submissions" in titles and "Export" not in titles and "Users" not in titles
    journal_screen = office._screen("Journal")
    assert journal_screen.property("view_only")
    office._backed_up_on_close = True
    office.close()
    viewer = gui.MainWindow(accounts, accounts.users["guest"])
    assert "Export" in [t for t, _ in viewer.screens]
    assert viewer._screen("Export").property("view_only")
    viewer._backed_up_on_close = True
    viewer.close()


def test_type_size_spinbox_ignores_wheel(qapp):
    class IgnoredEvent:
        ignored = False

        def ignore(self):
            self.ignored = True

    box = ClickOnlyDoubleSpinBox()
    box.setRange(5, 40)
    box.setValue(12)
    event = IgnoredEvent()
    box.wheelEvent(event)
    assert event.ignored
    assert box.value() == 12
