"""Shared pieces for the program window: app state, background jobs, small helpers."""

from __future__ import annotations

import traceback
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QObject, QThread, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QComboBox, QDoubleSpinBox, QFrame, QLabel, QMessageBox, QSpinBox,
                               QWidget)

from ..settings.load_save import IssueFolder, JournalFolder


class AppState(QObject):
    """The journal and issue currently open. Screens listen to its signals."""

    journal_changed = Signal()
    issue_changed = Signal()
    data_changed = Signal()   # articles or settings changed somewhere
    message = Signal(str)

    def __init__(self):
        super().__init__()
        self.journal: JournalFolder | None = None
        self.issue: IssueFolder | None = None
        self.user_name: str = ""
        self.is_admin: bool = True

    def log(self, action: str, detail: str = "") -> None:
        """One line in the journal's activity log (admin can read it)."""
        from ..safety import log

        log(self.journal, self.user_name, action, detail)

    def open_journal(self, folder: Path) -> None:
        self.journal = JournalFolder.create(folder)
        self.log("Opened journal", str(folder))
        issues = self.journal.list_issues()
        self.issue = issues[-1] if issues else None
        self.journal_changed.emit()
        self.issue_changed.emit()

    def open_issue(self, issue: IssueFolder | None) -> None:
        self.issue = issue
        self.issue_changed.emit()


class Worker(QThread):
    """Runs a slow job (LibreOffice, PDF building) without freezing the window."""

    progress = Signal(str)
    finished_ok = Signal(object)
    failed = Signal(str)

    _alive: set = set()

    def __init__(self, job: Callable[[Callable[[str], None]], object], parent=None):
        super().__init__(parent)
        self._job = job
        Worker._alive.add(self)
        self.finished.connect(lambda: Worker._alive.discard(self))

    @classmethod
    def wait_all(cls, milliseconds: int = 120000) -> None:
        """Let running jobs finish before the window closes (a thread destroyed while running stops
        the program with an error)."""
        for worker in list(cls._alive):
            try:
                if worker.isRunning():
                    worker.wait(milliseconds)
            except RuntimeError:          # already deleted
                pass

    def start(self, *args) -> None:
        owner = self.parent()
        if isinstance(owner, QWidget) and getattr(owner.window(), "closed", False):
            Worker._alive.discard(self)          # the window is gone: nobody is waiting for the result
            return
        super().start(*args)

    def run(self) -> None:
        try:
            result = self._job(self.progress.emit)
        except Exception as error:
            self.failed.emit(f"{error}\n\n{traceback.format_exc()}")
            return
        self.finished_ok.emit(result)


def open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def open_file(path: Path) -> None:
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def info(parent: QWidget, title: str, text: str) -> None:
    QMessageBox.information(parent, title, text)


def error(parent: QWidget, title: str, text: str) -> None:
    QMessageBox.critical(parent, title, text)


def ask(parent: QWidget, title: str, text: str) -> bool:
    return QMessageBox.question(parent, title, text) == QMessageBox.StandardButton.Yes


class ClickOnlyComboBox(QComboBox):
    """A closed drop-down only changes after an explicit selection."""

    def wheelEvent(self, event) -> None:
        event.ignore()


def combo(items: list[tuple[str, str]], current: str = "") -> QComboBox:
    """A drop-down showing labels and storing values: items = [(value, label), ...]."""
    box = ClickOnlyComboBox()
    for value, label in items:
        box.addItem(label, value)
    set_combo(box, current)
    return box


def set_combo(box: QComboBox, value: str) -> None:
    index = box.findData(value)
    if index >= 0:
        box.setCurrentIndex(index)


class ClickOnlyDoubleSpinBox(QDoubleSpinBox):
    """A numeric field that never changes just because the pointer wheels over it."""

    def wheelEvent(self, event) -> None:
        event.ignore()


class ClickOnlySpinBox(QSpinBox):
    """An integer field that changes only through explicit editing or arrow clicks."""

    def wheelEvent(self, event) -> None:
        event.ignore()


def spin(value: float, low: float, high: float, step: float = 0.5, decimals: int = 1,
         suffix: str = "", *, click_only: bool = True) -> QDoubleSpinBox:
    box = ClickOnlyDoubleSpinBox() if click_only else QDoubleSpinBox()
    box.setRange(low, high)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setValue(value)
    if suffix:
        box.setSuffix(suffix)
    return box


def int_spin(value: int, low: int, high: int, *, click_only: bool = True) -> QSpinBox:
    box = ClickOnlySpinBox() if click_only else QSpinBox()
    box.setRange(low, high)
    box.setValue(value)
    return box


def heading(text: str) -> QLabel:
    label = QLabel(f"<b>{text}</b>")
    label.setContentsMargins(0, 8, 0, 2)
    return label


def note(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet("color: #555;")
    return label


def line() -> QFrame:
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.HLine)
    frame.setFrameShadow(QFrame.Shadow.Sunken)
    return frame


class NeedsIssue(QLabel):
    """Shown on screens that need an open issue."""

    def __init__(self):
        super().__init__("Create or open an issue first (Issue screen, 'New issue').")
        self.setWordWrap(True)


# --------------------------------------------------------------------------- view-only screens

SAFE_BUTTON_WORDS = ("open", "show", "preview", "refresh", "search", "view", "save statistics",
                     "save author", "volume author", "earlier versions", "page", "zoom", "next", "previous")


class _StayOff(QObject):
    """Keeps a switched-off button off: screens switch their buttons on again when a row is chosen."""

    def eventFilter(self, obj, event) -> bool:
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.Type.EnabledChange and obj.property("view_only_locked") and obj.isEnabled():
            obj.setEnabled(False)
        return False


def lock_off(button, owner) -> None:
    """Switch a button off for good (for people who may only look)."""
    keeper = owner.property("_stay_off")
    if keeper is None:
        keeper = _StayOff(owner)
        owner.setProperty("_stay_off", keeper)
    button.setProperty("view_only_locked", True)
    button.installEventFilter(keeper)
    button.setEnabled(False)


def make_view_only(widget) -> None:
    """Let a screen be looked at but not changed: text becomes read-only, choices
    and change buttons are switched off. Buttons that only open, show or
    preview something stay usable."""
    from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractSpinBox, QComboBox, QLineEdit,
                                   QPlainTextEdit, QSlider, QTextEdit)

    for child in widget.findChildren(QLineEdit):
        if child.placeholderText().lower().startswith("search"):
            continue
        child.setReadOnly(True)
    for child in widget.findChildren(QPlainTextEdit) + widget.findChildren(QTextEdit):
        child.setReadOnly(True)
    for child in widget.findChildren(QAbstractSpinBox):
        child.setReadOnly(True)
        child.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
    for child in widget.findChildren(QSlider):
        child.setEnabled(False)
    for child in widget.findChildren(QComboBox):
        if child.property("view_only_allowed"):
            continue
        child.setEnabled(False)
    for child in widget.findChildren(QAbstractItemView):
        child.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        child.setDragEnabled(False)
        child.setAcceptDrops(False)
    for child in widget.findChildren(QAbstractButton):
        text = child.text().replace("&", "").lower().strip()
        if child.property("view_only_allowed") or any(text.startswith(w) for w in SAFE_BUTTON_WORDS):
            continue
        if not text and not child.isCheckable():
            continue          # icon-only tool buttons (scrolling, tabs)
        lock_off(child, widget)
    widget.setProperty("view_only", True)


# ---------------------------------------------------------------------------- unsaved changes

def form_state(widget: QWidget) -> list:
    """The values of every entry box in a screen, to tell whether anything was changed since loading."""
    from PySide6.QtWidgets import (QAbstractButton, QAbstractSpinBox, QComboBox, QLineEdit, QListWidget,
                                   QPlainTextEdit, QTableWidget, QTextEdit)

    values: list = []
    for child in widget.findChildren(QWidget):
        if child.window() is not widget.window() or child.property("untracked"):
            continue                      # dialogs that belong to the screen; viewers and calculators
        if isinstance(child, QLineEdit):
            if isinstance(child.parent(), (QAbstractSpinBox, QComboBox)):
                continue
            values.append(child.text())
        elif isinstance(child, (QPlainTextEdit, QTextEdit)):
            if child.isReadOnly():
                continue
            values.append(child.toPlainText())
        elif isinstance(child, QComboBox):
            values.append(child.currentText())
        elif isinstance(child, QAbstractSpinBox):
            values.append(child.text())
        elif isinstance(child, QAbstractButton) and child.isCheckable():
            values.append(child.isChecked())
        elif isinstance(child, QTableWidget):
            values.append([[child.item(r, c).text() if child.item(r, c) else ""
                            for c in range(child.columnCount())] for r in range(child.rowCount())])
        elif isinstance(child, QListWidget):
            values.append([child.item(r).text() for r in range(child.count())])
    return values


def mark_clean(screen: QWidget) -> None:
    """Remember the screen's values as saved (call at the end of load() and after saving)."""
    screen._saved_state = form_state(screen)


def has_unsaved(screen: QWidget) -> bool:
    saved = getattr(screen, "_saved_state", None)
    return saved is not None and form_state(screen) != saved
