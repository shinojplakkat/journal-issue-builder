"""Backup settings, restore and the activity log (admin only)."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from ..safety import KEEP, BackupSettings, backup_folder, list_backups, read_log, restore_backup
from .common import error, info, int_spin, note


def _folder_row(parent, field: QLineEdit, title: str) -> QHBoxLayout:
    browse = QPushButton("Choose…")
    browse.clicked.connect(lambda: field.setText(QFileDialog.getExistingDirectory(parent, title, field.text())
                                                 or field.text()))
    row = QHBoxLayout()
    row.addWidget(field, 1)
    row.addWidget(browse)
    return row


class BackupSettingsDialog(QDialog):
    def __init__(self, parent, journal):
        super().__init__(parent)
        self.setWindowTitle("Backup settings")
        self.resize(640, 320)
        self.settings = BackupSettings.load()
        form = QFormLayout(self)
        form.addRow(note("A backup is a zip of the whole journal folder: details, issues, articles, submissions and "
                         "the exported PDFs (the print-shop files are left out). Automatic backups are skipped when "
                         "nothing has changed."))
        self.folder = QLineEdit(self.settings.folder)
        self.folder.setPlaceholderText(str(backup_folder(journal, BackupSettings())) + "  (default)")
        self.pen = QLineEdit(self.settings.pen_drive)
        self.pen.setPlaceholderText("A folder on the pen drive, e.g. E:\\JournalBackups")
        self.on_close = QCheckBox("When the program is closed")
        self.on_close.setChecked(self.settings.on_close)
        self.before_export = QCheckBox("Before every export")
        self.before_export.setChecked(self.settings.before_export)
        self.keep = int_spin(self.settings.keep or KEEP, 1, 500)
        form.addRow("Backup folder", _folder_row(self, self.folder, "Backup folder"))
        form.addRow("Pen drive folder", _folder_row(self, self.pen, "Folder on the pen drive"))
        form.addRow("Back up automatically", self.on_close)
        form.addRow("", self.before_export)
        form.addRow("Copies to keep", self.keep)
        last = self.settings.last_backup.replace("T", " ") if self.settings.last_backup else "never"
        waiting = len(self.settings.pending_pen_drive)
        form.addRow("Last backup", QLabel(last + (f"  ({waiting} waiting for the pen drive)" if waiting else "")))
        from ..safety import backups_size

        copies = list_backups(journal, self.settings)
        form.addRow("Space used", QLabel(f"{len(copies)} copies, {backups_size(journal, self.settings) / 1048576:.1f} MB "
                                         "in the backup folder"))
        form.addRow(note("When the pen drive is not plugged in, the backup is saved in the backup folder as usual "
                         "and copied to the pen drive the next time it is present."))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def accept(self) -> None:
        s = self.settings
        s.folder = self.folder.text().strip()
        s.pen_drive = self.pen.text().strip()
        s.on_close = self.on_close.isChecked()
        s.before_export = self.before_export.isChecked()
        s.keep = self.keep.value()
        if s.folder and s.pen_drive and Path(s.folder).resolve() == Path(s.pen_drive).resolve():
            error(self, "Backup settings", "The backup folder and the pen-drive folder must be different.")
            return
        s.save()
        super().accept()


class RestoreDialog(QDialog):
    """Unpack a backup into a new, empty folder (the open journal is never overwritten)."""

    def __init__(self, parent, journal):
        super().__init__(parent)
        self.setWindowTitle("Restore a backup")
        self.resize(620, 420)
        self.restored: Path | None = None
        layout = QVBoxLayout(self)
        layout.addWidget(note("Choose a backup. It is unpacked into a new empty folder, which then opens as the "
                              "journal; the current folder is left as it is."))
        self.listing = QListWidget()
        for path in list_backups(journal):
            stamp = datetime.fromtimestamp(path.stat().st_mtime).strftime("%d %b %Y, %H:%M")
            item = QListWidgetItem(f"{stamp}   {path.name}   ({path.stat().st_size // 1024} KB)")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            self.listing.addItem(item)
        layout.addWidget(self.listing, 1)
        other = QPushButton("Another zip file (e.g. on the pen drive)…")
        other.clicked.connect(self.choose_other)
        layout.addWidget(other)
        buttons = QDialogButtonBox()
        restore = buttons.addButton("Restore…", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton(QDialogButtonBox.StandardButton.Cancel)
        restore.clicked.connect(self.restore)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def choose_other(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Backup", "", "Journal backups (*.zip)")
        if path:
            item = QListWidgetItem(Path(path).name)
            item.setData(Qt.ItemDataRole.UserRole, path)
            self.listing.insertItem(0, item)
            self.listing.setCurrentRow(0)

    def restore(self) -> None:
        item = self.listing.currentItem()
        if item is None:
            info(self, "Restore", "Choose a backup first.")
            return
        folder = QFileDialog.getExistingDirectory(self, "Choose an EMPTY folder for the restored journal")
        if not folder:
            return
        try:
            self.restored = restore_backup(Path(item.data(Qt.ItemDataRole.UserRole)), Path(folder))
        except (OSError, ValueError, FileExistsError) as problem:
            error(self, "Restore", str(problem))
            return
        self.accept()


class ActivityLogDialog(QDialog):
    def __init__(self, parent, journal):
        super().__init__(parent)
        self.setWindowTitle("Activity log")
        self.resize(900, 520)
        self.entries = read_log(journal)
        layout = QVBoxLayout(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search user, action or detail…")
        self.search.textChanged.connect(self.fill)
        layout.addWidget(self.search)
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["When", "User", "Action", "Detail"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table, 1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.fill()

    def fill(self) -> None:
        text = self.search.text().strip().casefold()
        self.table.setRowCount(0)
        for entry in self.entries:
            values = (entry.get("time", "").replace("T", " "), entry.get("user", ""), entry.get("action", ""),
                      entry.get("detail", ""))
            if text and text not in " ".join(values).casefold():
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(value))
