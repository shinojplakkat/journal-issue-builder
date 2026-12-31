"""The program window (blueprint M14)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QButtonGroup, QStackedWidget,
                               QToolBar, QVBoxLayout, QWidget, QDialog)

from .. import __version__
from ..tools.libreoffice import LIBREOFFICE
from .common import AppState, ClickOnlyComboBox, error, open_folder
from .about import AboutDialog
from .login import ChangePasswordDialog, UsersDialog, sign_in
from .screens.books import BooksScreen
from .screens.cover_print import CoverPrintScreen
from .screens.design import DesignScreen
from .screens.export import ExportScreen
from .screens.issue import IssueScreen, NewIssueDialog
from .screens.journal import JournalScreen
from .screens.layout import LayoutScreen
from .screens.offprints import OffprintsScreen
from .screens.past_issues import PastIssuesScreen
from .screens.review import ReviewScreen
from .screens.statistics import StatisticsScreen
from .screens.submissions import SubmissionsScreen
from .screens.users import UsersScreen

APP_NAME = "Journal Issue Builder"

APP_STYLESHEET = """
QWidget { color: #1f2937; font-size: 10pt; }
QMainWindow, QDialog { background: #f3f6fb; }
QToolBar { background: #ffffff; border: 0; border-bottom: 1px solid #dbe3ef; spacing: 10px; padding: 6px 10px; }
QMenuBar { background: #ffffff; border-bottom: 1px solid #e2e8f0; padding: 3px 8px; }
QMenuBar::item { padding: 6px 10px; border-radius: 6px; }
QMenuBar::item:selected, QMenu::item:selected { background: #e8efff; color: #1d4ed8; }
QMenu { background: #ffffff; border: 1px solid #dbe3ef; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 12px; border-radius: 5px; }
QTabWidget::pane { background: #f3f6fb; border: 0; }
QTabBar::tab { background: #e9eef6; color: #475569; padding: 7px 12px; margin-right: 4px; border-top-left-radius: 9px; border-top-right-radius: 9px; }
QTabBar::tab:selected { background: #ffffff; color: #1d4ed8; font-weight: 600; }
QPushButton#mainNavigationButton { text-align: left; padding: 10px 12px; border: 0; background: transparent; }
QPushButton#mainNavigationButton:hover { background: #e8efff; }
QPushButton#mainNavigationButton:checked { background: #dbeafe; color: #1d4ed8; font-weight: 600; }
QGroupBox { background: #ffffff; border: 1px solid #dce4ef; border-radius: 11px; margin-top: 14px; padding: 14px 10px 10px 10px; font-weight: 600; }
QGroupBox::title { subcontrol-origin: margin; left: 12px; padding: 0 5px; color: #334155; }
QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTableWidget, QListWidget, QTreeWidget {
  background: #ffffff; border: 1px solid #cbd5e1; border-radius: 7px; padding: 5px 7px; selection-background-color: #dbeafe; selection-color: #1e3a8a;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {
  border: 1px solid #3b82f6;
}
QComboBox::drop-down {
  subcontrol-origin: padding;
  subcontrol-position: top right;
  width: 26px;
  border-left: 1px solid #cbd5e1;
  border-top-right-radius: 7px;
  border-bottom-right-radius: 7px;
}
QComboBox::down-arrow { width: 10px; height: 10px; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {
  subcontrol-origin: padding;
  width: 22px;
  border-left: 1px solid #cbd5e1;
}
QSpinBox::up-arrow, QSpinBox::down-arrow, QDoubleSpinBox::up-arrow, QDoubleSpinBox::down-arrow {
  width: 10px;
  height: 10px;
}
QPushButton { background: #e9eff8; border: 1px solid #d2dce9; border-radius: 8px; padding: 8px 13px; color: #24364b; }
QPushButton:hover { background: #dce8f8; border-color: #a9c4e8; }
QPushButton:pressed { background: #cbdcf3; }
QPushButton:disabled { color: #94a3b8; background: #eef2f7; }
QCheckBox { spacing: 7px; }
QHeaderView::section { background: #eef3f9; color: #334155; border: 0; border-bottom: 1px solid #dbe3ef; padding: 8px; font-weight: 600; }
QScrollArea { background: transparent; border: 0; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 3px; }
QScrollBar::handle:vertical { background: #c2ccda; border-radius: 5px; min-height: 28px; }
QScrollBar::handle:vertical:hover { background: #94a3b8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QStatusBar { background: #ffffff; border-top: 1px solid #dbe3ef; color: #64748b; }
"""


def default_journal_folder() -> Path:
    documents = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation)
    base = Path(documents) if documents else Path.home()
    return base / APP_NAME / "Sample Journal"


class MainWindow(QMainWindow):
    def __init__(self, accounts=None, user=None):
        super().__init__()
        self.accounts = accounts
        self.user = user
        app = QApplication.instance()
        if app is not None:
            app.setStyle("Fusion")
            app.setStyleSheet(APP_STYLESHEET)
        self.setWindowTitle(f"{APP_NAME} {__version__}")
        self.settings = QSettings("JournalIssueBuilder", "JournalIssueBuilder")
        self._fit_to_available_screen()
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.WindowMinimizeButtonHint |
                            Qt.WindowType.WindowMaximizeButtonHint | Qt.WindowType.WindowCloseButtonHint)
        self.state = AppState()
        if user is not None:
            self.state.user_name = user.name
            self.state.is_admin = user.is_admin
        self._backed_up_on_close = False

        toolbar = QToolBar("Issue")
        toolbar.setMovable(False)
        self.addToolBar(toolbar)
        self.journal_label = QLabel()
        self.issue_box = ClickOnlyComboBox()
        self.issue_box.setMinimumWidth(320)
        self.issue_box.activated.connect(self.issue_chosen)
        new_issue = QPushButton("New issue…")
        new_issue.clicked.connect(self.new_issue)
        bar = QWidget()
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(6, 2, 6, 2)
        bar_layout.addWidget(self.journal_label, 1)
        bar_layout.addWidget(QLabel("Issue:"))
        bar_layout.addWidget(self.issue_box)
        bar_layout.addWidget(new_issue)
        self.issue_bar = bar
        toolbar.addWidget(self.issue_bar)

        self.book_label = QLabel("")
        self.book_bar = QWidget()
        book_layout = QHBoxLayout(self.book_bar)
        book_layout.setContentsMargins(6, 2, 6, 2)
        book_layout.addWidget(QLabel("Book:"))
        book_layout.addWidget(self.book_label)
        book_layout.addStretch()
        self.book_bar.setVisible(False)
        toolbar.addWidget(self.book_bar)

        self.tabs = QStackedWidget()
        # One flat list of screens, in the order the work is done.
        self.screens = [
            ("Journal", JournalScreen(self.state)),
            ("Submissions", SubmissionsScreen(self.state)),
            ("Issue", IssueScreen(self.state)),
            ("Review", ReviewScreen(self.state)),
            ("Design", DesignScreen(self.state)),
            ("Layout", LayoutScreen(self.state)),
            ("Cover and print", CoverPrintScreen(self.state)),
            ("Export", ExportScreen(self.state)),
            ("Offprints", OffprintsScreen(self.state)),
            ("Past issues", PastIssuesScreen(self.state, self.open_past_issue)),
            ("Statistics", StatisticsScreen(self.state)),
            ("Books", BooksScreen(self.settings, self.state)),
        ]
        if self.accounts is not None and self.user is not None and self.user.is_admin:
            self.screens.append(("Users", UsersScreen(self.state, self.accounts, self.change_password)))
        self.screens = [(title, screen) for title, screen in self.screens if self.permission(title) != "none"]
        for title, screen in self.screens:
            if self.permission(title) == "view":
                from .common import make_view_only

                make_view_only(screen)
            self.tabs.addWidget(screen)

        navigation_panel = QWidget()
        navigation_panel.setObjectName("mainNavigationPanel")
        navigation_panel.setFixedWidth(180)
        navigation_layout = QVBoxLayout(navigation_panel)
        navigation_layout.setContentsMargins(8, 10, 8, 10)
        navigation_layout.setSpacing(4)
        self.navigation_group = QButtonGroup(self)
        self.navigation_group.setExclusive(True)
        self.navigation_buttons = []
        for index, (title, _screen) in enumerate(self.screens):
            button = QPushButton(title)
            button.setObjectName("mainNavigationButton")
            button.setCheckable(True)
            button.setMinimumHeight(38)
            self.navigation_group.addButton(button, index)
            navigation_layout.addWidget(button)
            self.navigation_buttons.append(button)
        navigation_layout.addStretch()
        self.navigation_group.idClicked.connect(self.tabs.setCurrentIndex)

        central = QWidget()
        central_layout = QHBoxLayout(central)
        central_layout.setContentsMargins(0, 0, 0, 0)
        central_layout.setSpacing(0)
        central_layout.addWidget(navigation_panel)
        central_layout.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self.statusBar().showMessage("Ready")
        if self.user is not None:
            self.statusBar().addPermanentWidget(QLabel(f"Signed in as {self.user.name}  "))
        self.statusBar().setSizeGripEnabled(True)
        self.build_menus()
        self.state.journal_changed.connect(self.refresh_issue_list)
        self.state.issue_changed.connect(self.refresh_issue_list)
        self.state.message.connect(lambda text: self.statusBar().showMessage(text, 8000))

        self.tabs.currentChanged.connect(self._tab_changed)
        self._tab_changed(self.tabs.currentIndex())
        books_screen = next((screen for name, screen in self.screens if name == "Books"), None)
        if books_screen is not None:
            books_screen.book_changed.connect(self._book_changed)
        if self.permission("Issue") != "edit":
            new_issue.setEnabled(False)
        past_screen = next((screen for name, screen in self.screens if name == "Past issues"), None)
        if past_screen is not None and self.permission("Export") != "edit":
            from .common import lock_off

            lock_off(past_screen.reexport_button, past_screen)     # re-exporting makes new PDFs
            past_screen.reexport_button.setToolTip("Re-exporting needs permission to export.")

    SCREEN_AREAS = {"Journal": "journal", "Submissions": "submissions", "Issue": "issues", "Review": "issues",
                    "Design": "design", "Layout": "design", "Cover and print": "design", "Export": "export",
                    "Offprints": "export", "Books": "export", "Past issues": "past", "Statistics": "statistics",
                    "Users": "users"}

    def permission(self, title_or_area: str) -> str:
        """none, view or edit for a screen title or an area, for the signed-in user."""
        area = self.SCREEN_AREAS.get(title_or_area, title_or_area)
        if self.accounts is None or self.user is None:
            return "edit"
        if area == "users":
            return "edit" if self.user.is_admin else "none"
        return self.accounts.permission(self.user, area)

    def build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for text, slot in (("New journal folder…", self.new_journal), ("Open journal folder…", self.open_journal),
                           ("Show journal folder", lambda: self.state.journal and open_folder(self.state.journal.root)),
                           ("Show issue folder", lambda: self.state.issue and open_folder(self.state.issue.path))):
            action = QAction(text, self)
            action.triggered.connect(slot)
            file_menu.addAction(action)
        file_menu.addSeparator()
        for text, slot, area in (("Back up now", lambda: self.backup_now("manual"), None),
                                 ("Backup settings…", self.backup_settings, "backups"),
                                 ("Restore a backup…", self.restore_backup, "backups")):
            if area and self.permission(area) != "edit":
                continue
            action = QAction(text, self)
            action.triggered.connect(slot)
            file_menu.addAction(action)
        file_menu.addSeparator()
        password = QAction("Change my password…", self)
        password.triggered.connect(self.change_password)
        file_menu.addAction(password)
        if self.user is None or self.user.is_admin:
            users = QAction("Users…", self)
            users.triggered.connect(self.manage_users)
            file_menu.addAction(users)
            activity = QAction("Activity log…", self)
            activity.triggered.connect(self.activity_log)
            file_menu.addAction(activity)
        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)
        help_menu = self.menuBar().addMenu("&Help")
        check = QAction("System check…", self)
        check.triggered.connect(self.system_check)
        help_menu.addAction(check)
        about = QAction("About", self)
        about.triggered.connect(lambda: AboutDialog(self).exec())
        help_menu.addAction(about)

    def _fit_to_available_screen(self) -> None:
        screen = QApplication.primaryScreen()
        if screen is None:
            self.resize(1100, 700)
            self.setMinimumSize(680, 480)
            return
        area = screen.availableGeometry()
        width = max(600, area.width() - 48)
        height = max(480, area.height() - 72)
        self.setMinimumSize(min(760, width), min(540, height))
        self.resize(width, height)
        self.move(area.x() + (area.width() - width) // 2,
                  area.y() + (area.height() - height) // 2)

    def start(self) -> None:
        last = self.settings.value("journal_folder", "")
        folder = Path(last) if last else default_journal_folder()
        setup = getattr(self.accounts, "setup", None) or {}
        if setup.get("journal") == "new" or (setup and not (folder / "journal.json").is_file()):
            # First-run setup chose a new, empty journal: its own folder next to the old one.
            from ..settings.load_save import safe_name

            title = setup.get("details", {}).get("title", "") or "New Journal"
            base = default_journal_folder().parent / safe_name(title, 60)
            folder, n = base, 2
            while folder.exists() and any(folder.iterdir()):
                folder = base.with_name(f"{base.name} {n}")
                n += 1
        first_run = not (folder / "journal.json").is_file()
        try:
            self.state.open_journal(folder)
        except OSError as problem:
            error(self, "Journal folder", f"Could not open {folder}:\n{problem}")
            return
        self.settings.setValue("journal_folder", str(folder))
        if setup:
            from .login import apply_setup_details

            if first_run:
                # A new journal starts with empty details rather than the sample ones.
                journal = self.state.journal.load_journal()
                for key in ("title", "short_title", "abbreviation", "print_issn", "e_issn", "publisher",
                            "address", "website", "email", "editor_in_chief"):
                    setattr(journal, key, "")
                journal.editors, journal.board = [], []
                journal.title = "New Journal"
                self.state.journal.save_journal(journal)
            if setup.get("details") or setup.get("logo"):
                apply_setup_details(self.state.journal, setup.get("details", {}), setup.get("logo", ""))
            self.state.log("First-run setup", f"administrator {self.user.name if self.user else ''}")
            self.state.journal_changed.emit()
        if self.user is not None:
            self.state.log("Signed in")
        if not first_run:
            self.check_version()
        if first_run and not self.state.journal.list_issues():
            from datetime import date
            issue = self.state.journal.create_issue(1, 1, "January", date.today().year + 1)
            self.state.open_issue(issue)
            QMessageBox.information(self, "Welcome", f"The journal folder is:\n{folder}\n\nAdd or correct the journal's details on the Journal screen, then add articles on the Issue screen.")
        if LIBREOFFICE.find() is None:
            QMessageBox.warning(self, "LibreOffice not found", LIBREOFFICE.install_hint + "\n\nWithout LibreOffice, Word and ODT articles cannot be laid out.")

    def refresh_issue_list(self) -> None:
        journal = self.state.journal
        self.issue_box.clear()
        if journal is None:
            return
        self.journal_label.setText(f"<b>{journal.load_journal().title}</b>")
        current = self.state.issue.path if self.state.issue else None
        for issue in journal.list_issues():
            self.issue_box.addItem(issue.load().label, str(issue.path))
            if current is not None and issue.path == current:
                self.issue_box.setCurrentIndex(self.issue_box.count() - 1)

    def _book_changed(self, title: str) -> None:
        self.book_label.setText(title or "(no book selected)")

    SAVE_METHODS = {"Journal": "save", "Issue": "save_issue", "Layout": "save", "Cover and print": "save"}

    def confirm_leave(self, screen_index: int | None) -> bool:
        """Before leaving a screen with unsaved changes: Save, Discard or stay. True = may leave."""
        from .common import has_unsaved

        if screen_index is None or not 0 <= screen_index < len(self.screens):
            return True
        title, screen = self.screens[screen_index]
        method = self.SAVE_METHODS.get(title)
        if method is None or not screen.isEnabled() or not has_unsaved(screen):
            return True
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle("Unsaved changes")
        box.setText(f"The {title} screen has changes that are not saved.")
        save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Discard changes", QMessageBox.ButtonRole.DestructiveRole)
        box.addButton("Stay here", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.exec()
        if box.clickedButton() is save:
            getattr(screen, method)()
            return not has_unsaved(screen)      # still unsaved: the save was stopped (a question was declined)
        if box.clickedButton() is discard:
            screen.load()
            return True
        return False

    def _tab_changed(self, index: int) -> None:
        if not 0 <= index < len(self.screens):
            return
        previous = getattr(self, "_current_tab", None)
        if previous is not None and previous != index and not self.confirm_leave(previous):
            self.tabs.blockSignals(True)
            self.tabs.setCurrentIndex(previous)
            self.tabs.blockSignals(False)
            self.navigation_buttons[previous].setChecked(True)
            return
        self._current_tab = index
        title = self.screens[index][0]
        on_books = title == "Books"
        self.issue_bar.setVisible(not on_books)
        self.book_bar.setVisible(on_books)
        self.navigation_buttons[index].setChecked(True)

    def issue_chosen(self) -> None:
        if not self.confirm_leave(getattr(self, "_current_tab", None)):
            self.refresh_issue_list()
            return
        path = self.issue_box.currentData()
        if path and self.state.journal and (self.state.issue is None or str(self.state.issue.path) != path):
            match = [i for i in self.state.journal.list_issues() if str(i.path) == path]
            if match:
                self.state.open_issue(match[0])

    def open_past_issue(self, issue) -> None:
        self.state.open_issue(issue)
        self.go_to("Issue")

    def _screen(self, title: str):
        return next((screen for name, screen in self.screens if name == title), None)

    def go_to(self, title: str) -> None:
        screen = self._screen(title)
        if screen is not None:
            self.tabs.setCurrentIndex(self.tabs.indexOf(screen))

    def new_issue(self) -> None:
        journal = self.state.journal
        if journal is None:
            return
        issues = [i.load() for i in journal.list_issues()]
        last = issues[-1] if issues else None
        # Suggest the next issue: the month after the last one by the journal's frequency.
        from datetime import date as _date

        from ..settings.models import MONTHS, months_between_issues

        step = months_between_issues(journal.load_journal().frequency)
        if last and last.month in MONTHS:
            index = MONTHS.index(last.month) + step
            year, month = last.year + index // 12, MONTHS[index % 12]
        else:
            year, month = (last.year if last else _date.today().year), (last.month if last else MONTHS[_date.today().month - 1])
        dialog = NewIssueDialog(self, last.volume if last else 1, (last.number + 1) if last else 1, year, month)
        if dialog.exec():
            try:
                issue = journal.create_issue(dialog.volume.value(), dialog.number.value(),
                                             dialog.month.currentData(), dialog.year.value(),
                                             dialog.title.text().strip())
            except FileExistsError as problem:
                error(self, "New issue", str(problem))
                return
            self.state.open_issue(issue)
            self.state.log("New issue", issue.load().label)
            self.go_to("Issue")

    def new_journal(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Choose an empty folder for the new journal")
        if folder:
            self.switch_journal(Path(folder))

    def open_journal(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Open a journal folder (it contains journal.json)")
        if folder:
            if not (Path(folder) / "journal.json").is_file():
                error(self, "Open journal", "That folder has no journal.json. Use 'New journal folder' instead.")
                return
            self.switch_journal(Path(folder))

    def switch_journal(self, folder: Path) -> None:
        self.state.open_journal(folder)
        self.settings.setValue("journal_folder", str(folder))
        self.check_version()
        self.tabs.setCurrentIndex(0)

    def check_version(self) -> None:
        """Warn about a journal saved by a newer version; back up before the
        first use by a new version."""
        from ..safety import check_program_version

        if self.state.journal is None:
            return
        try:
            kind, notes = check_program_version(self.state.journal, self.state.user_name)
        except (OSError, ValueError):
            return
        if kind == "newer":
            QMessageBox.warning(self, "Newer journal", "\n\n".join(notes))
        elif notes:
            self.statusBar().showMessage(" ".join(notes), 15000)

    def change_password(self) -> None:
        if self.accounts is None or self.user is None:
            error(self, "Change password", "Sign-in is not active in this window.")
            return
        ChangePasswordDialog(self.accounts, self.user.name, self).exec()

    def manage_users(self) -> None:
        if self.accounts is None:
            error(self, "Users", "Sign-in is not active in this window.")
            return
        if any(name == "Users" for name, _ in self.screens):
            self.go_to("Users")
        else:
            UsersDialog(self.accounts, self).exec()

    # ------------------------------------------------------------------ backups and log

    def backup_now(self, reason: str = "manual", quiet: bool = False) -> bool:
        from ..safety import BackupSettings, make_backup

        if self.state.journal is None:
            return False
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            target, notes = make_backup(self.state.journal, reason, BackupSettings.load(), self.state.user_name)
        except Exception as problem:
            QApplication.restoreOverrideCursor()
            error(self, "Backup", f"The backup could not be made: {problem}")
            return False
        QApplication.restoreOverrideCursor()
        if target is None:
            if not quiet:
                QMessageBox.information(self, "Backup", "\n\n".join(notes))
            return True
        if not quiet:
            QMessageBox.information(self, "Backup", "\n\n".join([f"Saved {target}"] + notes))
        elif any("not plugged in" in n for n in notes):
            QMessageBox.information(self, "Backup", notes[-1])
        else:
            self.statusBar().showMessage(f"Backup saved: {target.name}", 8000)
        return True

    def backup_settings(self) -> None:
        if self.state.journal is None:
            return
        from .safety_dialogs import BackupSettingsDialog

        if BackupSettingsDialog(self, self.state.journal).exec():
            self.state.log("Backup settings changed")

    def restore_backup(self) -> None:
        if self.state.journal is None:
            return
        from .safety_dialogs import RestoreDialog

        dialog = RestoreDialog(self, self.state.journal)
        if dialog.exec() and dialog.restored is not None:
            self.state.log("Restored a backup", f"into {dialog.restored}")
            self.switch_journal(dialog.restored)
            self.state.log("Opened restored journal", str(dialog.restored))

    def activity_log(self) -> None:
        if self.state.journal is None or (self.user is not None and not self.user.is_admin):
            return
        from .safety_dialogs import ActivityLogDialog

        ActivityLogDialog(self, self.state.journal).exec()

    def closeEvent(self, event) -> None:
        from ..safety import BackupSettings

        if not self.confirm_leave(getattr(self, "_current_tab", None)):
            event.ignore()
            return

        if not self._backed_up_on_close and self.state.journal is not None:
            self._backed_up_on_close = True
            self.state.log("Signed out" if self.user is not None else "Closed the program")
            if BackupSettings.load().on_close:
                self.backup_now("on-close", quiet=True)
        from .common import Worker

        # A preview timer must not start a new job in a window that is already closed.
        self.closed = True
        for timer in self.findChildren(QTimer):
            timer.stop()
        Worker.wait_all()
        super().closeEvent(event)

    def system_check(self) -> None:
        import contextlib
        import io
        from ..doctor import run_doctor
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            run_doctor()
        dialog = QDialog(self)
        dialog.setWindowTitle("System check")
        dialog.resize(760, 420)
        text = QPlainTextEdit(buffer.getvalue())
        text.setReadOnly(True)
        layout = QVBoxLayout(dialog)
        layout.addWidget(text)
        dialog.exec()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setStyle("Fusion")
    app.setStyleSheet(APP_STYLESHEET)
    try:
        from PySide6.QtGui import QIcon

        from ..appicon import icon_file

        app.setWindowIcon(QIcon(str(icon_file())))
    except Exception:
        pass
    try:   # bundled Malayalam font for LibreOffice, installed for this user if missing
        from ..settings.script_fonts import ensure_bundled_fonts

        ensure_bundled_fonts()
    except Exception:
        pass
    signed_in = sign_in()
    if signed_in is None:
        return 0
    accounts, user = signed_in
    window = MainWindow(accounts, user)
    window.show()
    window.start()
    from .common import Worker

    app.aboutToQuit.connect(Worker.wait_all)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
