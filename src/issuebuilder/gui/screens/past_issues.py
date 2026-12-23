"""Browse and reopen issues stored in the current journal folder."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QAbstractItemView, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...settings.load_save import IssueFolder
from ..common import AppState, Worker, ask, info, note, open_file, open_folder


class PastIssuesScreen(QWidget):
    def __init__(self, state: AppState, open_issue_callback):
        super().__init__()
        self.state = state
        self.open_issue_callback = open_issue_callback
        self._issues: dict[str, IssueFolder] = {}

        root = QVBoxLayout(self)
        root.addWidget(QLabel("<h2>Past issues</h2>"))
        root.addWidget(note("Browse every issue saved in this journal. Reopen an issue to review or update it, "
                            "or open its exported PDFs and output folder."))
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search by year, volume, issue number or title…")
        self.search.textChanged.connect(self.refresh)
        refresh_button = QPushButton("Refresh list")
        refresh_button.clicked.connect(self.refresh)
        bar.addWidget(self.search, 1)
        bar.addWidget(refresh_button)
        root.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Year", "Volume", "Issue", "Month", "Title", "Articles / export"])
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.cellDoubleClicked.connect(lambda *_: self.open_selected())
        self.table.itemSelectionChanged.connect(self._selection_changed)
        root.addWidget(self.table, 1)

        buttons = QHBoxLayout()
        self.open_issue_button = QPushButton("Open selected issue")
        self.open_issue_button.clicked.connect(self.open_selected)
        self.open_output_button = QPushButton("Open output folder")
        self.open_output_button.clicked.connect(self.open_output)
        self.open_pdf_button = QPushButton("Open electronic issue PDF")
        self.open_pdf_button.clicked.connect(self.open_pdf)
        self.reexport_button = QPushButton("Re-export with current details…")
        self.reexport_button.setToolTip("Make this issue's PDFs again with the journal details as they are now "
                                        "(for example a newly received ISSN). The old PDFs are replaced; "
                                        "the articles and page numbers stay the same.")
        self.reexport_button.clicked.connect(self.reexport)
        for button in (self.open_issue_button, self.open_output_button, self.open_pdf_button,
                       self.reexport_button):
            buttons.addWidget(button)
        buttons.addStretch()
        root.addLayout(buttons)
        self.status = note("")
        root.addWidget(self.status)
        self.worker: Worker | None = None

        state.journal_changed.connect(self.refresh)
        state.issue_changed.connect(self._select_current)
        state.data_changed.connect(self.refresh)
        self._selection_changed()

    def refresh(self, *_args) -> None:
        current_path = str(self.state.issue.path) if self.state.issue else ""
        journal = self.state.journal
        self.table.setRowCount(0)
        self._issues.clear()
        if journal is None:
            self._selection_changed()
            return
        query = self.search.text().strip().casefold()
        issues = reversed(journal.list_issues())
        for folder in issues:
            settings = folder.load()
            searchable = f"{settings.year} {settings.volume} {settings.number} {settings.month} {settings.title}".casefold()
            if query and query not in searchable:
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            count = len(folder.load_articles(settings))
            pdf = self._electronic_pdf(folder)
            export = f"{count} article(s) · {'PDF available' if pdf else 'not exported yet'}"
            values = (str(settings.year), str(settings.volume), str(settings.number), settings.month,
                      settings.title or "(untitled issue)", export)
            for column, value in enumerate(values):
                item = QTableWidgetItem(value)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, str(folder.path))
                self.table.setItem(row, column, item)
            self._issues[str(folder.path)] = folder
            if str(folder.path) == current_path:
                self.table.selectRow(row)
        self._selection_changed()

    def _selected_folder(self) -> IssueFolder | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return self._issues.get(item.data(Qt.ItemDataRole.UserRole)) if item else None

    def _selection_changed(self) -> None:
        enabled = self._selected_folder() is not None
        self.open_issue_button.setEnabled(enabled)
        self.open_output_button.setEnabled(enabled)
        self.reexport_button.setEnabled(enabled and not (self.worker is not None and self.worker.isRunning()))
        self.open_pdf_button.setEnabled(enabled and self._selected_folder() is not None and
                                        self._electronic_pdf(self._selected_folder()) is not None)

    def _select_current(self) -> None:
        self.refresh()

    @staticmethod
    def _electronic_pdf(folder: IssueFolder) -> Path | None:
        candidates = [path for path in folder.output.glob("*_electronic_issue.pdf")
                      if "pdfa" not in path.stem.casefold()]
        return max(candidates, key=lambda path: path.stat().st_mtime) if candidates else None

    def open_selected(self) -> None:
        folder = self._selected_folder()
        if folder:
            self.open_issue_callback(folder)

    def open_output(self) -> None:
        folder = self._selected_folder()
        if folder:
            open_folder(folder.output)

    def open_pdf(self) -> None:
        folder = self._selected_folder()
        pdf = self._electronic_pdf(folder) if folder else None
        if pdf:
            open_file(pdf)
        elif folder:
            info(self, "Issue PDF", "This issue has no exported electronic issue PDF yet. Open the issue and export it first.")

    def reexport(self) -> None:
        folder = self._selected_folder()
        journal = self.state.journal
        if folder is None or journal is None or (self.worker is not None and self.worker.isRunning()):
            return
        settings = folder.load()
        j = journal.load_journal()
        from ...settings.issn import issn_line

        line = issn_line(j) or "no ISSN yet"
        if not ask(self, "Re-export issue",
                   f"{settings.label} will be exported again with the journal details as they are now "
                   f"({line}).\n\nIts old PDFs are replaced. Continue?"):
            return
        from ...outputs.export import run_export

        self.status.setText(f"Exporting {settings.label} again…")
        self.reexport_button.setEnabled(False)
        self.state.log("Re-export", settings.label)
        self.worker = Worker(lambda progress: run_export(journal, folder, progress, force=True), self)
        self.worker.progress.connect(self.status.setText)
        self.worker.finished_ok.connect(lambda result, f=folder: self._reexported(f, result))
        self.worker.failed.connect(lambda text: (self.status.setText("The re-export failed."),
                                                 info(self, "Re-export", text.splitlines()[-1][:400]),
                                                 self._selection_changed()))
        self.worker.start()

    def _reexported(self, folder: IssueFolder, result) -> None:
        self._selection_changed()
        label = folder.load().label
        if getattr(result, "ok", True):
            self.status.setText(f"{label}: exported again; the PDFs in its output folder are new.")
            info(self, "Re-export", f"{label} was exported again. Upload the new PDFs from its output folder "
                                    "to the website.")
        else:
            self.status.setText(f"{label}: the re-export did not finish.")
            info(self, "Re-export", "\n".join(getattr(result, "notes", [])[-5:]))
        self.refresh()
