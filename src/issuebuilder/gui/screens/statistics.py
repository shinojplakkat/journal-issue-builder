"""Statistics screen: journal figures, the author list and the volume author index."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout,
                               QWidget)
from PySide6.QtCore import Qt

from ... import statistics as st
from ..common import AppState, error, info, note, open_file


def _table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)
    return table


class StatisticsScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.stats: st.Statistics | None = None
        self.people: list[st.AuthorRecord] = []

        root = QVBoxLayout(self)
        root.addWidget(QLabel("<h2>Statistics and authors</h2>"))
        root.addWidget(note("Figures from the published issues and the submission register, for annual reports "
                            "and indexing applications; and every author who has published in the journal."))
        bar = QHBoxLayout()
        for text, slot in (("Refresh", self.refresh), ("Save statistics (CSV)…", self.save_stats),
                           ("Save author list (CSV)…", self.save_authors),
                           ("Volume author index (Word)…", self.author_index)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            bar.addWidget(button)
        bar.addStretch()
        root.addLayout(bar)

        self.figures = _table(["Measure", "Value"])
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(QLabel("<b>Figures</b>"))
        left_layout.addWidget(self.figures)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search authors, ORCID or institution…")
        self.search.textChanged.connect(self.fill_authors)
        self.authors = _table(["Name", "ORCID", "Affiliation", "Articles"])
        self.authors.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.authors.cellDoubleClicked.connect(self.show_author)
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(QLabel("<b>Authors</b> (double-click for their articles)"))
        right_layout.addWidget(self.search)
        right_layout.addWidget(self.authors)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.addWidget(left)
        split.addWidget(right)
        split.setSizes([420, 600])
        root.addWidget(split, 1)
        state.journal_changed.connect(self.refresh)
        state.data_changed.connect(self._mark_stale)
        self._stale = True

    def _mark_stale(self) -> None:
        self._stale = True

    def showEvent(self, event) -> None:
        if self._stale:
            self.refresh()
        super().showEvent(event)

    def refresh(self) -> None:
        journal = self.state.journal
        if journal is None:
            return
        try:
            self.stats = st.collect(journal)
            self.people = st.author_database(journal)
        except Exception as problem:
            error(self, "Statistics", f"The figures could not be collected: {problem}")
            return
        self._stale = False
        self.figures.setRowCount(0)
        for measure, value in self.stats.rows():
            row = self.figures.rowCount()
            self.figures.insertRow(row)
            self.figures.setItem(row, 0, QTableWidgetItem(measure))
            self.figures.setItem(row, 1, QTableWidgetItem(value))
        self.fill_authors()

    def fill_authors(self) -> None:
        text = self.search.text().strip().casefold()
        self.authors.setRowCount(0)
        for index, person in enumerate(self.people):
            if text and text not in f"{person.name} {person.orcid} {person.affiliation}".casefold():
                continue
            row = self.authors.rowCount()
            self.authors.insertRow(row)
            item = QTableWidgetItem(person.name)
            item.setData(Qt.ItemDataRole.UserRole, index)
            self.authors.setItem(row, 0, item)
            self.authors.setItem(row, 1, QTableWidgetItem(person.orcid))
            self.authors.setItem(row, 2, QTableWidgetItem(person.affiliation))
            self.authors.setItem(row, 3, QTableWidgetItem(str(len(person.articles))))

    def show_author(self, row: int, _column: int) -> None:
        index = self.authors.item(row, 0).data(Qt.ItemDataRole.UserRole)
        person = self.people[index]
        lines = [f"{a['issue']}: {a['title']}" + (f" (pp. {a['pages']})" if a["pages"] else "")
                 for a in person.articles]
        info(self, person.name, "\n".join(filter(None, [person.email, person.affiliation, ""] + lines)))

    def _save_target(self, title: str, name: str, pattern: str) -> Path | None:
        start = str(self.state.journal.root / name) if self.state.journal else name
        path, _ = QFileDialog.getSaveFileName(self, title, start, pattern)
        return Path(path) if path else None

    def save_stats(self) -> None:
        if self.stats is None:
            self.refresh()
        if self.stats is None:
            return
        target = self._save_target("Save statistics", "journal_statistics.csv", "CSV (*.csv)")
        if target:
            open_file(st.write_csv(self.stats, target))

    def save_authors(self) -> None:
        target = self._save_target("Save author list", "authors.csv", "CSV (*.csv)")
        if target:
            open_file(st.write_author_csv(self.people, target))

    def author_index(self) -> None:
        journal = self.state.journal
        if journal is None:
            return
        volumes = sorted({i.load().volume for i in journal.list_issues()})
        if not volumes:
            info(self, "Author index", "There are no issues yet.")
            return
        volume, ok = QInputDialog.getItem(self, "Author index", "Volume:", [str(v) for v in volumes],
                                          len(volumes) - 1, False)
        if not ok:
            return
        target = self._save_target("Save author index", f"volume{volume}_author_index.docx", "Word (*.docx)")
        if target:
            title = journal.load_journal().title
            open_file(st.volume_author_index(journal, int(volume), target, title))
