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


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_window_and_screens(qapp, tmp_path, monkeypatch):
    # Dialogs would wait for a click; answer them automatically.
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: QMessageBox.StandardButton.Ok)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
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

    journal_screen = window._screen("Journal")
    journal_screen.fields["title"].setText("My Test Journal")
    journal_screen.save()
    assert window.state.journal.load_journal().title == "My Test Journal"

    review = window._screen("Review")
    review.load()
    assert review.table.rowCount() == 2
    review.label_changed(1, "heading1")
    assert issue.load_article("a01").blocks[1].label == "heading1"

    design = window._screen("Design")
    design.load()
    design.radios["contemporary"].setChecked(True)
    design.keep_details.setChecked(False)
    monkeypatch.setattr(design, "update_preview", lambda: None)
    design.apply()
    journal = window.state.journal.load_journal()
    assert journal.design_template == "contemporary" and journal.reference_style == "apa7"
    assert journal.title == "Contemporary Arts and Culture Review"
    assert issue.load().layout.page_size == "170x240"
    assert issue.load().cover.front_image.startswith("cover_")
    design.load()
    design.columns.setCurrentIndex(design.columns.findData("2"))
    design.save()
    assert issue.load().layout.columns == 2

    layout_screen = window._screen("Layout")
    layout_screen.load()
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

    cover = window._screen("Cover and print")
    cover.load()
    cover.calculate()
    assert "Spine" in cover.result.text()

    export = window._screen("Export")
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
    assert subs.table.rowCount() == 1 and "overdue" in subs.table.item(0, 5).text()
    subs.table.selectRow(0)
    assert subs.current is not None and subs.current.number == sub.number
    subs.status.setCurrentIndex(subs.status.findData("Accepted"))
    assert subs.decision_date.text(), "the decision date is filled in"
    subs.save_details()
    assert editorial.load().submissions[0].status == "Accepted"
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
    dialog = login.LoginDialog(accounts)
    assert dialog.name.text() == "admin"
    dialog.password.setText("wrong")
    dialog.sign_in()
    assert dialog.user is None and "not correct" in dialog.message.text()
    dialog.password.setText("admin")
    dialog.sign_in()
    assert dialog.user is not None and dialog.user.must_change
    shown = []
    monkeypatch.setattr(login, "show_recovery_code", lambda parent, code: shown.append(code))
    change = login.ChangePasswordDialog(accounts, "admin")
    change.first.setText("better-pass")
    change.second.setText("better-pass")
    change.change()
    assert shown and accounts.login("admin", "better-pass") is not None
    users = login.UsersDialog(accounts)
    assert users.list.count() == 1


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
