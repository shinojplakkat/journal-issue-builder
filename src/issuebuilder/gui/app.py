"""The program window (blueprint M14)."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QStandardPaths, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QHBoxLayout, QLabel, QMainWindow,
                               QMessageBox, QPlainTextEdit, QPushButton, QButtonGroup, QStackedWidget,
                               QTabWidget, QToolBar, QToolButton, QVBoxLayout, QWidget, QDialog)

from .. import __version__
from ..tools.libreoffice import LIBREOFFICE
from .common import AppState, ClickOnlyComboBox, error, open_folder
from .about import AboutDialog
from .screens.books import BooksScreen
from .screens.cover_template import CoverTemplateScreen
from .screens.export import ExportScreen
from .screens.issue import IssueScreen, NewIssueDialog
from .screens.journal import JournalScreen
from .screens.layout import LayoutScreen
from .screens.offprints import OffprintsScreen
from .screens.past_issues import PastIssuesScreen
from .screens.review import ReviewScreen
from .screens.template import TemplateScreen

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
    def __init__(self):
        super().__init__()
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

        self.ribbon = QToolBar("Section actions")
        self.ribbon.setObjectName("contextualRibbon")
        self.ribbon.setMovable(False)
        self.ribbon.setFloatable(False)
        self.ribbon.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.ribbon_title = QLabel()
        self.ribbon_title.setMinimumWidth(125)
        self.ribbon.addWidget(self.ribbon_title)
        self._ribbon_actions = []
        self.addToolBar(self.ribbon)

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
        self.screens = [
            ("Journal", JournalScreen(self.state)),
            ("Issue", IssueScreen(self.state)),
            ("Review", ReviewScreen(self.state)),
            ("Layout", LayoutScreen(self.state)),
            ("Cover and template", CoverTemplateScreen(self.state)),
            ("Export", ExportScreen(self.state)),
            ("Offprints", OffprintsScreen(self.state)),
            ("Past issues", PastIssuesScreen(self.state, self.open_past_issue)),
            ("Book Publishing", BooksScreen(self.settings, self.state)),
        ]
        for title, screen in self.screens:
            self.tabs.addWidget(screen)

        navigation_panel = QWidget()
        navigation_panel.setObjectName("mainNavigationPanel")
        navigation_panel.setFixedWidth(180)
        navigation_layout = QVBoxLayout(navigation_panel)
        navigation_layout.setContentsMargins(8, 10, 8, 10)
        navigation_layout.setSpacing(4)
        navigation_layout.addWidget(QLabel("<b>Navigation</b>"))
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
        self.statusBar().setSizeGripEnabled(True)
        self.build_menus()
        self.state.journal_changed.connect(self.refresh_issue_list)
        self.state.issue_changed.connect(self.refresh_issue_list)
        self.state.message.connect(lambda text: self.statusBar().showMessage(text, 8000))
        self.state.issue_changed.connect(self._refresh_active_ribbon)
        self.state.journal_changed.connect(self._refresh_active_ribbon)
        self.state.data_changed.connect(self._refresh_active_ribbon)

        self.tabs.currentChanged.connect(self._tab_changed)
        for _title, screen in self.screens:
            for nested_tabs in screen.findChildren(QTabWidget):
                nested_tabs.currentChanged.connect(self._refresh_active_ribbon)
        self._tab_changed(self.tabs.currentIndex())
        books_screen = self.screens[-1][1]
        books_screen.book_changed.connect(self._book_changed)

    def build_menus(self) -> None:
        file_menu = self.menuBar().addMenu("&File")
        for text, slot in (("New journal folder…", self.new_journal), ("Open journal folder…", self.open_journal),
                           ("Show journal folder", lambda: self.state.journal and open_folder(self.state.journal.root)),
                           ("Show issue folder", lambda: self.state.issue and open_folder(self.state.issue.path))):
            action = QAction(text, self)
            action.triggered.connect(slot)
            file_menu.addAction(action)
        file_menu.addSeparator()
        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)
        window_menu = self.menuBar().addMenu("&Window")
        minimize = QAction("Minimize window", self)
        minimize.setShortcut("Ctrl+Shift+I")
        minimize.triggered.connect(self.showMinimized)
        window_menu.addAction(minimize)
        maximize = QAction("Maximize window", self)
        maximize.setShortcut("Ctrl+Shift+M")
        maximize.triggered.connect(self.showMaximized)
        window_menu.addAction(maximize)
        restore = QAction("Restore window size", self)
        restore.setShortcut("Ctrl+Shift+N")
        restore.triggered.connect(self.showNormal)
        window_menu.addAction(restore)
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
        first_run = not (folder / "journal.json").is_file()
        try:
            self.state.open_journal(folder)
        except OSError as problem:
            error(self, "Journal folder", f"Could not open {folder}:\\n{problem}")
            return
        self.settings.setValue("journal_folder", str(folder))
        if first_run and not self.state.journal.list_issues():
            from datetime import date
            issue = self.state.journal.create_issue(1, 1, "January", date.today().year + 1)
            self.state.open_issue(issue)
            QMessageBox.information(self, "Welcome", f"A sample journal was created in:\\n{folder}\\n\\nReplace the sample details on the Journal screen, then add articles on the Issue screen.")
        if LIBREOFFICE.find() is None:
            QMessageBox.warning(self, "LibreOffice not found", LIBREOFFICE.install_hint + "\\n\\nWithout LibreOffice, Word and ODT articles cannot be laid out.")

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

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._refresh_active_ribbon()

    def _tab_changed(self, index: int) -> None:
        title = self.screens[index][0]
        on_books = title == "Book Publishing"
        self.issue_bar.setVisible(not on_books)
        self.book_bar.setVisible(on_books)
        self.navigation_buttons[index].setChecked(True)
        self._refresh_active_ribbon()

    def _refresh_active_ribbon(self, *_args) -> None:
        index = self.tabs.currentIndex()
        if index < 0:
            return
        title, screen = self.screens[index]
        self.ribbon_title.setText(f"<b>{title}</b>")
        for action in self._ribbon_actions:
            widget = self.ribbon.widgetForAction(action)
            self.ribbon.removeAction(action)
            if widget is not None:
                widget.deleteLater()
        self._ribbon_actions.clear()
        for source in screen.findChildren(QPushButton):
            if not source.isVisible() or not source.text().strip():
                continue
            button = QToolButton(self.ribbon)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
            button.setText(source.text())
            button.setToolTip(source.toolTip() or source.text())
            button.setEnabled(source.isEnabled())
            button.clicked.connect(lambda _checked=False, target=source: target.click())
            self._ribbon_actions.append(self.ribbon.addWidget(button))

    def issue_chosen(self) -> None:
        path = self.issue_box.currentData()
        if path and self.state.journal and (self.state.issue is None or str(self.state.issue.path) != path):
            match = [i for i in self.state.journal.list_issues() if str(i.path) == path]
            if match:
                self.state.open_issue(match[0])

    def open_past_issue(self, issue) -> None:
        self.state.open_issue(issue)
        self.tabs.setCurrentIndex(self.tabs.indexOf(self.screens[1][1]))

    def new_issue(self) -> None:
        journal = self.state.journal
        if journal is None:
            return
        issues = [i.load() for i in journal.list_issues()]
        last = issues[-1] if issues else None
        dialog = NewIssueDialog(self, last.volume if last else 1, (last.number + 1) if last else 1,
                                last.year if last else 2027)
        if dialog.exec():
            try:
                issue = journal.create_issue(dialog.volume.value(), dialog.number.value(),
                                             dialog.month.currentData(), dialog.year.value(),
                                             dialog.title.text().strip())
            except FileExistsError as problem:
                error(self, "New issue", str(problem))
                return
            self.state.open_issue(issue)
            self.tabs.setCurrentIndex(self.tabs.indexOf(self.screens[1][1]))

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
        self.tabs.setCurrentIndex(0)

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
    window = MainWindow()
    window.show()
    window.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
