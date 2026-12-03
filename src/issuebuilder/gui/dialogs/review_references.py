"""Review, verify and format an article's reference list."""
from __future__ import annotations

from datetime import datetime
import re
import time

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel,
                               QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...references import STYLES, check_reference, in_text_mismatches
from ...settings.models import Article
from ..common import Worker, error, note

_HEADING = re.compile(r"^\s*(?:references|bibliography|works cited|works consulted|literature cited|sources)\s*:?\s*$", re.I)


class ReferenceReviewDialog(QDialog):
    def __init__(self, article: Article, save_article, parent: QWidget | None = None, style: str = "mla9"):
        super().__init__(parent)
        self.style = style if style in STYLES else "mla9"
        self.style_name = STYLES[self.style]
        self.article = article
        self.save_article = save_article
        self.rows: list[tuple[int, object]] = []
        self.worker: Worker | None = None
        self.saved_changes = False
        self._loading_rows = False
        self.setWindowTitle("Check and format references")
        self.resize(1100, 620)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Check", "Best result", ("Works Cited" if style == "mla9" else "Reference list") + " entry (editable)", "Save"])
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().resizeSection(0, 160)
        self.table.horizontalHeader().resizeSection(1, 260)
        self.table.horizontalHeader().resizeSection(3, 145)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setWordWrap(True)
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked |
                                   QAbstractItemView.EditTrigger.EditKeyPressed |
                                   QAbstractItemView.EditTrigger.SelectedClicked)
        self.table.itemChanged.connect(self._citation_edited)

        self.note = QLabel(f"Journal reference style: {self.style_name} (change it on the Design screen). Each reference "
                           "is looked up in Crossref, OpenAlex and Google Books; a reference with no online record "
                           "is formatted from its own text and marked 'Please check'. Review every entry before "
                           "saving. Only the reference list is changed: in-text citations are listed below for "
                           "you to correct in the article.")
        self.note.setWordWrap(True)
        self.progress = note("")
        self.check_button = QPushButton("Check all online")
        self.check_button.clicked.connect(self.check_all)
        self.apply_button = QPushButton(f"Use selected result ({self.style_name})")
        self.apply_button.clicked.connect(self.apply_selected)
        self.open_button = QPushButton("Open selected online record")
        self.open_button.clicked.connect(self.open_selected)
        buttons_row = QHBoxLayout()
        buttons_row.addWidget(self.check_button)
        buttons_row.addWidget(self.apply_button)
        buttons_row.addWidget(self.open_button)
        buttons_row.addStretch()

        box = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Save).setText("Save all and close")
        box.accepted.connect(self.commit)
        box.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.note)
        layout.addLayout(buttons_row)
        layout.addWidget(self.progress)
        layout.addWidget(self.table, 1)
        layout.addWidget(box)

        self._load_blocks()
        body = " ".join(b.text for b in article.blocks if b.label in ("body", "other", "abstract"))
        wrong = in_text_mismatches(body, self.style)
        if wrong:
            shown = ", ".join(dict.fromkeys(wrong))
            self.progress.setText(f"In-text citations that do not follow {self.style_name}: {shown[:400]}"
                                  + ("…" if len(shown) > 400 else ""))
        if not self.rows:
            self.note.setText("No reference paragraphs are labelled as references. In the review table, label each "
                              "bibliography paragraph as References, then reopen this tool.")
            self.check_button.setEnabled(False)
            self.apply_button.setEnabled(False)

    def _load_blocks(self) -> None:
        self._loading_rows = True
        self.rows.clear()
        for index, block in enumerate(self.article.blocks):
            if block.label != "references" or not block.text.strip() or _HEADING.match(block.text):
                continue
            self.rows.append((index, block))
            row = self.table.rowCount()
            self.table.insertRow(row)
            status = block.reference_status or "unchecked"
            if block.reference_source:
                status += f" · {block.reference_source}"
            status_item = QTableWidgetItem(status)
            status_item.setFlags(status_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            status_item.setData(Qt.ItemDataRole.UserRole, None)
            best = block.reference_match or "Not checked yet"
            if block.reference_match_url:
                best += f"\n{block.reference_match_url}"
            if block.reference_score:
                best += f"\nSimilarity: {block.reference_score:.0%}"
            best_item = QTableWidgetItem(best)
            best_item.setFlags(best_item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            citation = QTableWidgetItem(block.text)
            citation.setData(Qt.ItemDataRole.UserRole, index)
            citation.setData(Qt.ItemDataRole.UserRole + 1, list(block.italic_terms))
            citation.setData(Qt.ItemDataRole.UserRole + 2, block.reference_style)
            self.table.setItem(row, 0, status_item)
            self.table.setItem(row, 1, best_item)
            self.table.setItem(row, 2, citation)
            save_button = QPushButton("Saved" if block.reference_saved else "Save this reference")
            save_button.setEnabled(not block.reference_saved)
            save_button.clicked.connect(lambda _checked=False, row=row: self.save_row(row))
            self.table.setCellWidget(row, 3, save_button)
            self.table.setRowHeight(row, 76)
        self._loading_rows = False

    def _citation_edited(self, item: QTableWidgetItem) -> None:
        if self._loading_rows or item.column() != 2:
            return
        button = self.table.cellWidget(item.row(), 3)
        if button is not None:
            button.setText("Save changes")
            button.setEnabled(True)

    def check_all(self) -> None:
        if self.worker and self.worker.isRunning():
            return
        refs = [(index, self.table.item(row, 2).text()) for row, (index, _block) in enumerate(self.rows)]
        self.check_button.setEnabled(False)
        self.apply_button.setEnabled(False)
        for row in range(self.table.rowCount()):
            button = self.table.cellWidget(row, 3)
            if button is not None:
                button.setEnabled(False)
        self.progress.setText(f"Checking {len(refs)} reference(s)…")

        def job(report):
            results = []
            for number, (_index, citation) in enumerate(refs, 1):
                report(f"Checking reference {number} of {len(refs)}…")
                results.append(check_reference(citation, self.style))
                if number < len(refs):
                    time.sleep(0.15)
            return results

        self.worker = Worker(job, self)
        self.worker.progress.connect(self.progress.setText)
        self.worker.finished_ok.connect(self._checks_finished)
        self.worker.failed.connect(self._checks_failed)
        self.worker.start()

    def _checks_finished(self, results: list[dict]) -> None:
        for row, result in enumerate(results):
            status = result.get("status", "no match")
            if result.get("detail") and status in ("unavailable", "no match"):
                status += " · lookup issue"
            status_item = self.table.item(row, 0)
            status_item.setText(status)
            status_item.setData(Qt.ItemDataRole.UserRole, result)
            save_button = self.table.cellWidget(row, 3)
            if save_button is not None:
                save_button.setText("Save this reference")
            title = result.get("match") or "No record found"
            provider = result.get("provider") or ""
            score = result.get("score", 0)
            best = f"{provider} · {title}" if provider else title
            if score:
                best += f"\nSimilarity: {score:.0%}"
            if result.get("url"):
                best += f"\n{result['url']}"
            self.table.item(row, 1).setText(best)
        self.check_button.setEnabled(True)
        self.apply_button.setEnabled(True)
        for row in range(self.table.rowCount()):
            button = self.table.cellWidget(row, 3)
            if button is not None:
                button.setEnabled(True)
        self.progress.setText("Online lookup finished. Select a row and inspect its result before using it.")

    def _checks_failed(self, message: str) -> None:
        self.check_button.setEnabled(True)
        self.apply_button.setEnabled(True)
        for row in range(self.table.rowCount()):
            button = self.table.cellWidget(row, 3)
            if button is not None:
                button.setEnabled(True)
        self.progress.setText("Online lookup failed.")
        error(self, "Reference lookup", message)

    def apply_selected(self) -> None:
        selected = sorted({index.row() for index in self.table.selectionModel().selectedRows()})
        if not selected:
            self.progress.setText("Select one or more reference rows first.")
            return
        applied = 0
        for row in selected:
            result = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole) or {}
            if not result.get("formatted"):
                continue
            citation = self.table.item(row, 2)
            citation.setText(result["formatted"])
            citation.setData(Qt.ItemDataRole.UserRole + 1, list(result.get("italic_terms", [])))
            citation.setData(Qt.ItemDataRole.UserRole + 2, self.style)
            applied += 1
        self.progress.setText(f"Applied {self.style_name} formatting to {applied} selected reference(s). "
                              "Edit any entry if needed, then save.")

    def open_selected(self) -> None:
        selected = self.table.selectionModel().selectedRows()
        if not selected:
            self.progress.setText("Select a reference row first.")
            return
        result = self.table.item(selected[0].row(), 0).data(Qt.ItemDataRole.UserRole) or {}
        url = result.get("url", "")
        if url:
            QDesktopServices.openUrl(QUrl(url))
        else:
            self.progress.setText("There is no online record link for this reference.")

    def _apply_row(self, row: int) -> tuple[object, str, str]:
        _block_index, block = self.rows[row]
        citation = self.table.item(row, 2)
        old = block.text
        updated = citation.text().strip()
        block.text = updated
        block.italic_terms = citation.data(Qt.ItemDataRole.UserRole + 1) or []
        block.reference_style = citation.data(Qt.ItemDataRole.UserRole + 2) or (self.style if old != updated else "")
        result = self.table.item(row, 0).data(Qt.ItemDataRole.UserRole) or {}
        if result:
            block.reference_status = result.get("status", "checked")
            block.reference_source = result.get("provider", "")
            block.reference_match = result.get("match", "")
            block.reference_match_url = result.get("url", "")
            block.reference_score = float(result.get("score", 0.0))
        block.reference_saved = True
        button = self.table.cellWidget(row, 3)
        if button is not None:
            button.setText("Saved")
            button.setEnabled(False)
        return block, old, updated

    def _record_changes(self, changes: list[tuple[str, str]]) -> None:
        if changes:
            self.article.correction_log.append({
                "time": datetime.now().astimezone().isoformat(timespec="minutes"),
                "action": "Reference list edited",
                "details": f"Saved {len(changes)} reference change(s); {self.style_name} output is applied during article export.",
            })

    def save_row(self, row: int) -> None:
        _block, old, updated = self._apply_row(row)
        self._record_changes([(old, updated)] if old != updated else [])
        self.save_article()
        self.saved_changes = True
        self.progress.setText(f"Reference {row + 1} saved. Other rows remain unchanged until you save them.")

    def commit(self) -> None:
        changes = []
        for row in range(len(self.rows)):
            _block, old, updated = self._apply_row(row)
            if old != updated:
                changes.append((old, updated))
        self._record_changes(changes)
        self.save_article()
        self.saved_changes = True
        self.accept()

    def reject(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.progress.setText("Wait for the online lookup to finish before closing this window.")
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.progress.setText("Wait for the online lookup to finish before closing this window.")
            event.ignore()
            return
        super().closeEvent(event)
