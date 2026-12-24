"""Submissions screen: register, double-blind peer review, plagiarism check,
author proof and letters. The office sends files to reviewers and authors;
the program keeps the record and makes the files."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (QAbstractItemView, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFileDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton,
                               QSizePolicy, QSplitter, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from ...editorial import RECOMMENDATIONS, STATUSES, Editorial, Register, Reviewer, Submission, reviewer_by_id
from ...settings.models import ARTICLE_TYPES
from ..common import AppState, Worker, ask, combo, error, info, note, open_file, open_folder, set_combo

DATE_HINT = "YYYY-MM-DD"
OPEN_STATUSES = {"Received", "Under plagiarism check", "Under review", "Revision requested", "Revised",
                 "Accepted", "In issue"}


def _valid_date(text: str) -> bool:
    if not text:
        return True
    try:
        date.fromisoformat(text)
        return True
    except ValueError:
        return False


def _item(text: str, colour: str | None = None) -> QTableWidgetItem:
    item = QTableWidgetItem(text)
    if colour:
        item.setBackground(QBrush(QColor(colour)))
    return item


class NewSubmissionDialog(QDialog):
    def __init__(self, parent, number: str):
        super().__init__(parent)
        self.setWindowTitle("New submission")
        self.resize(560, 300)
        form = QFormLayout(self)
        self.file = QLineEdit()
        self.file.setPlaceholderText("The manuscript as received (DOC, DOCX or ODT)")
        browse = QPushButton("Choose…")
        browse.clicked.connect(self.choose)
        row = QHBoxLayout()
        row.addWidget(self.file, 1)
        row.addWidget(browse)
        self.title = QLineEdit()
        self.authors = QLineEdit()
        self.authors.setPlaceholderText("Names as in the manuscript, separated by commas")
        self.email = QLineEdit()
        self.language = combo([("English", "English"), ("Malayalam", "Malayalam"), ("Sanskrit", "Sanskrit")])
        self.type = combo([(t, t) for t in ARTICLE_TYPES])
        self.received = QLineEdit(date.today().isoformat())
        self.received.setPlaceholderText(DATE_HINT)
        form.addRow("Manuscript number", QLabel(f"<b>{number}</b>"))
        form.addRow("File", row)
        form.addRow("Title", self.title)
        form.addRow("Authors", self.authors)
        form.addRow("Corresponding e-mail", self.email)
        form.addRow("Language", self.language)
        form.addRow("Type", self.type)
        form.addRow("Received on", self.received)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def choose(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Manuscript", "", "Manuscripts (*.docx *.doc *.odt *.rtf)")
        if path:
            self.file.setText(path)
            if not self.title.text():
                self.title.setText(Path(path).stem.replace("_", " "))

    def accept(self) -> None:
        if not self.title.text().strip():
            info(self, "New submission", "Type the title.")
            return
        if not _valid_date(self.received.text().strip()):
            info(self, "New submission", f"The date must be {DATE_HINT}.")
            return
        if self.file.text().strip() and not Path(self.file.text().strip()).is_file():
            info(self, "New submission", "The chosen file was not found.")
            return
        super().accept()


class ReviewersDialog(QDialog):
    """The journal's list of reviewers."""

    def __init__(self, parent, editorial: Editorial, register: Register):
        super().__init__(parent)
        self.editorial, self.register = editorial, register
        self.setWindowTitle("Reviewers")
        self.resize(820, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(note("Reviewers are known only to the office. Their names never appear on the copies "
                              "sent to authors. Untick 'Active' for reviewers no longer asked."))
        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "E-mail", "Affiliation", "Subjects", "Active"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self.table, 1)
        for reviewer in register.reviewers:
            self._add_row(reviewer)
        add = QPushButton("Add reviewer")
        add.clicked.connect(self.add)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        row = QHBoxLayout()
        row.addWidget(add)
        row.addStretch()
        row.addWidget(buttons)
        layout.addLayout(row)

    def _add_row(self, reviewer: Reviewer) -> None:
        row = self.table.rowCount()
        self.table.insertRow(row)
        ident = QTableWidgetItem(reviewer.id)
        ident.setFlags(ident.flags() & ~Qt.ItemFlag.ItemIsEditable)
        self.table.setItem(row, 0, ident)
        for col, value in enumerate((reviewer.name, reviewer.email, reviewer.affiliation, reviewer.expertise), 1):
            self.table.setItem(row, col, QTableWidgetItem(value))
        active = QTableWidgetItem()
        active.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        active.setCheckState(Qt.CheckState.Checked if reviewer.active else Qt.CheckState.Unchecked)
        self.table.setItem(row, 5, active)

    def add(self) -> None:
        name, ok = QInputDialog.getText(self, "Add reviewer", "Name:")
        if ok and name.strip():
            self._add_row(self.editorial.add_reviewer(self.register, name))

    def accept(self) -> None:
        for row in range(self.table.rowCount()):
            reviewer = reviewer_by_id(self.register, self.table.item(row, 0).text())
            if reviewer is None:
                continue
            text = lambda c: self.table.item(row, c).text().strip() if self.table.item(row, c) else ""
            reviewer.name, reviewer.email, reviewer.affiliation, reviewer.expertise = text(1), text(2), text(3), text(4)
            reviewer.active = self.table.item(row, 5).checkState() == Qt.CheckState.Checked
        super().accept()


class ReportDialog(QDialog):
    """Record a reviewer's report."""

    def __init__(self, parent, review, reviewer_name: str):
        super().__init__(parent)
        self.setWindowTitle(f"Report from {reviewer_name}")
        self.resize(560, 380)
        form = QFormLayout(self)
        self.returned = QLineEdit(review.returned or date.today().isoformat())
        self.returned.setPlaceholderText(DATE_HINT)
        self.recommendation = combo([(r, r or "(choose)") for r in RECOMMENDATIONS], review.recommendation)
        self.comments = QPlainTextEdit(review.comments)
        self.comments.setPlaceholderText("Summary of the report (used in the revision letter to the author)")
        self.file = QLineEdit()
        self.file.setPlaceholderText("Optional: the reviewer's report file")
        browse = QPushButton("Choose…")
        browse.clicked.connect(lambda: self.file.setText(QFileDialog.getOpenFileName(self, "Report")[0]
                                                         or self.file.text()))
        row = QHBoxLayout()
        row.addWidget(self.file, 1)
        row.addWidget(browse)
        form.addRow("Received on", self.returned)
        form.addRow("Recommendation", self.recommendation)
        form.addRow("Comments", self.comments)
        form.addRow("Report file", row)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def accept(self) -> None:
        if not _valid_date(self.returned.text().strip()):
            info(self, "Report", f"The date must be {DATE_HINT}.")
            return
        super().accept()


class SubmissionsScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.editorial: Editorial | None = None
        self.register = Register()
        self.current: Submission | None = None
        self.loading = False
        self.worker: Worker | None = None

        root = QVBoxLayout(self)
        root.addWidget(QLabel("<h2>Submissions</h2>"))
        root.addWidget(note("Register every manuscript, follow its double-blind review, record the plagiarism "
                            "check and proof, and make the letters. Files are kept in the journal folder "
                            "(editorial). Nothing is e-mailed by the program."))
        bar = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search number, title or author…")
        self.search.textChanged.connect(self.fill_table)
        self.filter = combo([("open", "In process"), ("all", "All")] + [(s, s) for s in STATUSES], "open")
        self.filter.currentIndexChanged.connect(self.fill_table)
        new = QPushButton("New submission…")
        new.clicked.connect(self.new_submission)
        reviewers = QPushButton("Reviewers…")
        reviewers.clicked.connect(self.manage_reviewers)
        bar.addWidget(self.search, 1)
        bar.addWidget(QLabel("Show"))
        bar.addWidget(self.filter)
        bar.addWidget(new)
        bar.addWidget(reviewers)
        root.addLayout(bar)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Number", "Received", "Title", "Language", "Status", "Reviews"])
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.selection_changed)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._details_tab(), "Details")
        self.tabs.addTab(self._review_tab(), "Peer review")
        self.tabs.addTab(self._checks_tab(), "Plagiarism and proof")
        self.tabs.addTab(self._letters_tab(), "Letters")
        self.tabs.setEnabled(False)

        split = QSplitter(Qt.Orientation.Vertical)
        split.setChildrenCollapsible(False)
        split.addWidget(self.table)
        split.addWidget(self.tabs)
        split.setSizes([260, 420])
        root.addWidget(split, 1)
        state.journal_changed.connect(self.load)

    # ------------------------------------------------------------------ tabs

    def _details_tab(self) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.number = QLabel()
        self.number.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.title = QLineEdit()
        self.authors = QLineEdit()
        self.email = QLineEdit()
        self.language = combo([("English", "English"), ("Malayalam", "Malayalam"), ("Sanskrit", "Sanskrit")])
        self.type = combo([(t, t) for t in ARTICLE_TYPES])
        self.received = QLineEdit()
        self.status = combo([(s, s) for s in STATUSES])
        self.decision_date = QLineEdit()
        self.decision_date.setPlaceholderText(DATE_HINT + " (filled when Accepted or Rejected is chosen)")
        self.notes = QPlainTextEdit()
        self.notes.setFixedHeight(56)
        form.addRow("Number", self.number)
        form.addRow("Title", self.title)
        form.addRow("Authors", self.authors)
        form.addRow("Corresponding e-mail", self.email)
        row = QHBoxLayout()
        row.addWidget(self.language)
        row.addWidget(QLabel("Type"))
        row.addWidget(self.type, 1)
        row.addWidget(QLabel("Received"))
        row.addWidget(self.received)
        form.addRow("Language", row)
        status_row = QHBoxLayout()
        status_row.addWidget(self.status)
        status_row.addWidget(QLabel("Decision date"))
        status_row.addWidget(self.decision_date, 1)
        form.addRow("Status", status_row)
        form.addRow("Notes", self.notes)
        grid.addLayout(form, 0, 0, Qt.AlignmentFlag.AlignTop)

        files = QGroupBox("Files")
        files_layout = QVBoxLayout(files)
        self.files = QListWidget()
        self.files.itemDoubleClicked.connect(lambda item: self._open_stored(item.text()))
        files_layout.addWidget(self.files)
        for text, slot in (("Add revised version…", self.add_version), ("Make blind copy", self.make_blind),
                           ("Open folder", self.open_submission_folder),
                           ("Add to current issue", self.add_to_issue)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            files_layout.addWidget(button)
        grid.addWidget(files, 0, 1)
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 1)
        save = QPushButton("Save")
        save.clicked.connect(self.save_details)
        save_row = QHBoxLayout()
        save_row.addStretch()
        save_row.addWidget(save)
        grid.addLayout(save_row, 1, 0, 1, 2)
        self.status.currentIndexChanged.connect(self._status_changed)
        return page

    def _review_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(note("Double-blind: reviewers receive the blind copy (made automatically when the "
                              "manuscript is first sent). Red rows are overdue."))
        self.reviews = QTableWidget(0, 6)
        self.reviews.setHorizontalHeaderLabels(["Reviewer", "Sent", "Due", "Received", "Recommendation",
                                                "Report"])
        self.reviews.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.reviews.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.reviews.verticalHeader().setVisible(False)
        self.reviews.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.reviews.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.reviews.cellDoubleClicked.connect(lambda *_: self.record_report())
        layout.addWidget(self.reviews, 1)
        row = QHBoxLayout()
        for text, slot in (("Send to a reviewer…", self.send_for_review), ("Record report…", self.record_report),
                           ("Open report", self.open_report), ("Remove", self.remove_review)):
            button = QPushButton(text)
            button.clicked.connect(slot)
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        return page

    def _checks_tab(self) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        plag = QGroupBox("Plagiarism check")
        form = QFormLayout(plag)
        self.plag_tool = QLineEdit()
        self.plag_tool.setPlaceholderText("e.g. DrillBit, iThenticate, Turnitin")
        self.plag_date = QLineEdit()
        self.plag_date.setPlaceholderText(DATE_HINT)
        self.plag_similarity = QDoubleSpinBox()
        self.plag_similarity.setRange(-1, 100)
        self.plag_similarity.setSpecialValueText("not recorded")
        self.plag_similarity.setSuffix(" %")
        self.plag_note = QLineEdit()
        self.plag_file = QLabel("")
        attach = QPushButton("Attach report…")
        attach.clicked.connect(lambda: self._attach("plagiarism"))
        form.addRow("Tool", self.plag_tool)
        form.addRow("Checked on", self.plag_date)
        form.addRow("Similarity", self.plag_similarity)
        form.addRow("Note", self.plag_note)
        form.addRow(self.plag_file, attach)
        proof = QGroupBox("Author proof")
        pform = QFormLayout(proof)
        self.proof_sent = QLineEdit()
        self.proof_sent.setPlaceholderText(DATE_HINT)
        self.proof_returned = QLineEdit()
        self.proof_returned.setPlaceholderText(DATE_HINT)
        self.proof_corrections = QPlainTextEdit()
        self.proof_corrections.setPlaceholderText("Corrections asked for by the author")
        self.proof_file = QLabel("")
        attach_proof = QPushButton("Attach proof PDF…")
        attach_proof.clicked.connect(lambda: self._attach("proof"))
        pform.addRow("Sent on", self.proof_sent)
        pform.addRow("Returned on", self.proof_returned)
        pform.addRow("Corrections", self.proof_corrections)
        pform.addRow(self.proof_file, attach_proof)
        save = QPushButton("Save")
        save.clicked.connect(self.save_details)
        side = QVBoxLayout()
        side.addStretch()
        side.addWidget(save)
        layout.addWidget(plag, 1)
        layout.addWidget(proof, 1)
        layout.addLayout(side)
        return page

    def _letters_tab(self) -> QWidget:
        from ...letters import KINDS

        page = QWidget()
        layout = QVBoxLayout(page)
        layout.addWidget(note("Each letter is made as a Word file and a PDF in the manuscript's folder, on the "
                              "journal letterhead. The request to review goes to the reviewer selected on the "
                              "Peer review tab. The certificate needs the article to be in an issue."))
        grid = QGridLayout()
        for n, (kind, label) in enumerate(KINDS.items()):
            button = QPushButton(label)
            button.clicked.connect(lambda _=False, k=kind: self.make_letter(k))
            grid.addWidget(button, n // 3, n % 3)
        layout.addLayout(grid)
        self.extra = QPlainTextEdit()
        self.extra.setPlaceholderText("Optional extra paragraph to add to the letter")
        self.extra.setFixedHeight(70)
        layout.addWidget(self.extra)
        self.letters = QListWidget()
        self.letters.itemDoubleClicked.connect(lambda item: self._open_stored(item.text()))
        layout.addWidget(QLabel("Letters made (double-click to open):"))
        layout.addWidget(self.letters, 1)
        return page

    # ------------------------------------------------------------------ data

    def load(self) -> None:
        if self.state.journal is None:
            return
        self.editorial = Editorial(self.state.journal)
        try:
            self.register = self.editorial.load()
        except (OSError, ValueError) as problem:
            error(self, "Submissions", f"The register could not be read: {problem}")
            self.register = Register()
        self.current = None
        self.fill_table()

    def refresh(self) -> None:
        """Read the register again (the Issue screen may have added or updated records)."""
        if self.editorial is None:
            return
        keep = self.current.number if self.current else None
        try:
            self.register = self.editorial.load()
        except (OSError, ValueError):
            return
        self.current = self.by_number(keep) if keep else None
        self.fill_table()
        self.show_current()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if self.state.journal is not None and self.editorial is not None:
            try:
                from ...editorial_sync import sync_issue

                if self.state.issue is not None:
                    sync_issue(self.state.journal, self.state.issue)
            except Exception:
                pass
            self.refresh()

    def save_register(self) -> None:
        if self.editorial is not None:
            self.editorial.save(self.register)

    def visible(self) -> list[Submission]:
        wanted = self.filter.currentData()
        text = self.search.text().strip().casefold()
        result = []
        for sub in reversed(self.register.submissions):
            if wanted == "open" and sub.status not in OPEN_STATUSES:
                continue
            if wanted not in ("open", "all") and sub.status != wanted:
                continue
            if text and text not in f"{sub.number} {sub.title} {sub.authors}".casefold():
                continue
            result.append(sub)
        return result

    def fill_table(self) -> None:
        keep = self.current.number if self.current else None
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        today = date.today()
        for sub in self.visible():
            row = self.table.rowCount()
            self.table.insertRow(row)
            overdue = any(r.overdue(today) for r in sub.reviews)
            returned = sum(1 for r in sub.reviews if r.returned)
            colour = "#ffe0e0" if overdue else None
            self.table.setItem(row, 0, _item(sub.number, colour))
            self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, sub.number)
            self.table.setItem(row, 1, _item(sub.received, colour))
            self.table.setItem(row, 2, _item(sub.title, colour))
            self.table.setItem(row, 3, _item(sub.language, colour))
            self.table.setItem(row, 4, _item(sub.status, colour))
            reviews = f"{returned} of {len(sub.reviews)}" if sub.reviews else ""
            self.table.setItem(row, 5, _item(reviews + ("  overdue" if overdue else ""), colour))
            if sub.number == keep:
                self.table.selectRow(row)
        self.table.blockSignals(False)
        self.selection_changed()

    def by_number(self, number: str) -> Submission | None:
        return next((s for s in self.register.submissions if s.number == number), None)

    def selection_changed(self) -> None:
        row = self.table.currentRow()
        item = self.table.item(row, 0) if row >= 0 and self.table.selectedItems() else None
        self.current = self.by_number(item.data(Qt.ItemDataRole.UserRole)) if item else None
        self.tabs.setEnabled(self.current is not None)
        self.show_current()

    def show_current(self) -> None:
        sub = self.current
        self.loading = True
        if sub is None:
            for field in (self.title, self.authors, self.email, self.received, self.decision_date):
                field.clear()
            self.notes.clear()
            self.number.clear()
            self.files.clear()
            self.reviews.setRowCount(0)
            self.letters.clear()
            self.loading = False
            return
        self.number.setText(f"<b>{sub.number}</b>" + (f"  ·  in {sub.issue_label}" if sub.issue_label else ""))
        self.title.setText(sub.title)
        self.authors.setText(sub.authors)
        self.email.setText(sub.corresponding_email)
        set_combo(self.language, sub.language)
        set_combo(self.type, sub.article_type)
        self.received.setText(sub.received)
        set_combo(self.status, sub.status)
        self.decision_date.setText(sub.decision_date)
        self.notes.setPlainText(sub.notes)
        self.files.clear()
        for name in sub.files:
            self.files.addItem(name)
        if sub.blind_file:
            self.files.addItem(sub.blind_file)
        self.fill_reviews()
        p = sub.plagiarism
        self.plag_tool.setText(p.tool)
        self.plag_date.setText(p.checked)
        self.plag_similarity.setValue(-1 if p.similarity is None else p.similarity)
        self.plag_note.setText(p.note)
        self.plag_file.setText(p.report_file or "No report attached")
        self.proof_sent.setText(sub.proof.sent)
        self.proof_returned.setText(sub.proof.returned)
        self.proof_corrections.setPlainText(sub.proof.corrections)
        self.proof_file.setText(sub.proof.proof_file or "No proof attached")
        self.fill_letters()
        self.loading = False

    def fill_reviews(self) -> None:
        sub = self.current
        self.reviews.setRowCount(0)
        if sub is None:
            return
        today = date.today()
        for review in sub.reviews:
            row = self.reviews.rowCount()
            self.reviews.insertRow(row)
            reviewer = reviewer_by_id(self.register, review.reviewer_id)
            colour = "#ffe0e0" if review.overdue(today) else ("#e8f5e9" if review.returned else None)
            name = f"{reviewer.name} ({reviewer.id})" if reviewer else review.reviewer_id
            for col, value in enumerate((name, review.sent, review.due, review.returned, review.recommendation,
                                         review.report_file)):
                self.reviews.setItem(row, col, _item(value, colour))

    def fill_letters(self) -> None:
        self.letters.clear()
        if self.current is None or self.editorial is None:
            return
        folder = self.editorial.folder(self.current)
        if folder.is_dir():
            for path in sorted(folder.glob("*_*_20*.pdf")) + sorted(folder.glob("*_*_20*.docx")):
                self.letters.addItem(path.name)

    def _status_changed(self) -> None:
        if self.loading or self.current is None:
            return
        if self.status.currentData() in ("Accepted", "Rejected") and not self.decision_date.text().strip():
            self.decision_date.setText(date.today().isoformat())

    def save_details(self) -> None:
        sub = self.current
        if sub is None:
            return
        dates = {"Received": self.received.text().strip(), "Decision date": self.decision_date.text().strip(),
                 "Plagiarism check date": self.plag_date.text().strip(),
                 "Proof sent": self.proof_sent.text().strip(), "Proof returned": self.proof_returned.text().strip()}
        wrong = [k for k, v in dates.items() if not _valid_date(v)]
        if wrong:
            info(self, "Check the dates", ", ".join(wrong) + f": use {DATE_HINT}.")
            return
        old_status = sub.status
        sub.title = self.title.text().strip()
        sub.authors = self.authors.text().strip()
        sub.corresponding_email = self.email.text().strip()
        sub.language = self.language.currentData()
        sub.article_type = self.type.currentData()
        sub.received = dates["Received"]
        sub.status = self.status.currentData()
        sub.decision_date = dates["Decision date"]
        if sub.status in ("Accepted", "Rejected"):
            sub.decision = sub.status
        sub.notes = self.notes.toPlainText().strip()
        sub.plagiarism.tool = self.plag_tool.text().strip()
        sub.plagiarism.checked = dates["Plagiarism check date"]
        value = self.plag_similarity.value()
        sub.plagiarism.similarity = None if value < 0 else value
        sub.plagiarism.note = self.plag_note.text().strip()
        sub.proof.sent = dates["Proof sent"]
        sub.proof.returned = dates["Proof returned"]
        sub.proof.corrections = self.proof_corrections.toPlainText().strip()
        self.save_register()
        if old_status != sub.status:
            self.state.log("Submission status", f"{sub.number}: {old_status} → {sub.status}")
        else:
            self.state.log("Submission updated", sub.number)
        try:
            from ...editorial_sync import submission_saved

            if submission_saved(self.state.journal, sub):
                self.state.message.emit(f"{sub.number} saved; the article in {sub.issue_label} was updated too")
                self.state.data_changed.emit()
            else:
                self.state.message.emit(f"{sub.number} saved")
        except (OSError, ValueError) as problem:
            info(self, "Article not updated", f"The article in the issue could not be updated: {problem}")
        self.fill_table()

    # ------------------------------------------------------------------ actions

    def new_submission(self) -> None:
        if self.editorial is None:
            return
        dialog = NewSubmissionDialog(self, self.editorial.next_number(self.register))
        if not dialog.exec():
            return
        source = Path(dialog.file.text().strip()) if dialog.file.text().strip() else None
        try:
            sub = self.editorial.add_submission(
                self.register, source, title=dialog.title.text().strip(), authors=dialog.authors.text().strip(),
                corresponding_email=dialog.email.text().strip(), language=dialog.language.currentData(),
                article_type=dialog.type.currentData())
        except OSError as problem:
            error(self, "New submission", f"The file could not be copied: {problem}")
            return
        sub.received = dialog.received.text().strip() or sub.received
        self.save_register()
        self.state.log("New submission", f"{sub.number}: {sub.title[:60]}")
        self.current = sub
        set_combo(self.filter, "open")
        self.fill_table()

    def manage_reviewers(self) -> None:
        if self.editorial is None:
            return
        if ReviewersDialog(self, self.editorial, self.register).exec():
            self.save_register()
            self.state.log("Reviewer list changed")
        else:
            self.register = self.editorial.load()
            self.current = self.by_number(self.current.number) if self.current else None
        self.fill_reviews()

    def add_version(self) -> None:
        if self.current is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Revised manuscript", "",
                                              "Manuscripts (*.docx *.doc *.odt *.rtf)")
        if not path:
            return
        self.editorial.add_version(self.current, Path(path))
        self.current.blind_file = ""     # the next reviewer gets a new blind copy
        if self.current.status in ("Under review", "Revision requested"):
            self.current.status = "Revised"
        self.save_register()
        self.state.log("Revised version added", self.current.number)
        self.show_current()
        self.fill_table()

    def make_blind(self) -> Path | None:
        if self.current is None:
            return None
        try:
            target = self.editorial.make_blind_copy(self.current)
        except Exception as problem:
            error(self, "Blind copy", f"The blind copy could not be made: {problem}")
            return None
        self.save_register()
        self.state.log("Blind copy made", self.current.number)
        self.show_current()
        info(self, "Blind copy", f"Made {target.name}. Open it and check that no names, affiliations or "
                                 "acknowledgements reveal the authors before sending it.")
        return target

    def open_submission_folder(self) -> None:
        if self.current is not None and self.editorial is not None:
            open_folder(self.editorial.folder(self.current))

    def _open_stored(self, name: str) -> None:
        if self.current is not None and self.editorial is not None:
            path = self.editorial.folder(self.current) / name
            if path.is_file():
                open_file(path)

    def send_for_review(self) -> None:
        sub = self.current
        if sub is None:
            return
        active = [r for r in self.register.reviewers if r.active]
        if not active:
            info(self, "Peer review", "Add reviewers first (Reviewers… button above).")
            return
        used = {r.reviewer_id for r in sub.reviews}
        labels = [f"{r.name} ({r.id})" + (f" — {r.expertise}" if r.expertise else "")
                  + ("  [already asked]" if r.id in used else "") for r in active]
        choice, ok = QInputDialog.getItem(self, "Send to a reviewer", "Reviewer:", labels, 0, False)
        if not ok:
            return
        days, ok = QInputDialog.getInt(self, "Send to a reviewer", "Days allowed for the report:", 21, 3, 120)
        if not ok:
            return
        reviewer = active[labels.index(choice)]
        if not sub.blind_file and sub.files:
            if self.make_blind() is None:
                return
        self.editorial.send_for_review(sub, reviewer, days)
        self.save_register()
        self.state.log("Sent for review", f"{sub.number} → {reviewer.id}")
        if ask(self, "Peer review", "Make the request letter for this reviewer now?"):
            self._letter("review_request", reviewer)
        self.show_current()
        self.fill_table()

    def _selected_review(self):
        row = self.reviews.currentRow()
        if self.current is None or row < 0 or row >= len(self.current.reviews):
            info(self, "Peer review", "Select a reviewer row first.")
            return None
        return self.current.reviews[row]

    def record_report(self) -> None:
        review = self._selected_review()
        if review is None:
            return
        reviewer = reviewer_by_id(self.register, review.reviewer_id)
        dialog = ReportDialog(self, review, reviewer.name if reviewer else review.reviewer_id)
        if not dialog.exec():
            return
        review.returned = dialog.returned.text().strip()
        review.recommendation = dialog.recommendation.currentData()
        review.comments = dialog.comments.toPlainText().strip()
        if dialog.file.text().strip() and Path(dialog.file.text().strip()).is_file():
            review.report_file = self.editorial.attach(self.current, Path(dialog.file.text().strip()),
                                                       f"report_{review.reviewer_id}")
        self.save_register()
        self.state.log("Review report recorded", f"{self.current.number} ← {review.reviewer_id}")
        self.show_current()
        self.fill_table()

    def open_report(self) -> None:
        review = self._selected_review()
        if review is not None and review.report_file:
            self._open_stored(review.report_file)

    def remove_review(self) -> None:
        review = self._selected_review()
        if review is not None and ask(self, "Peer review", "Remove this reviewer from the manuscript?"):
            self.current.reviews.remove(review)
            self.save_register()
            self.show_current()
            self.fill_table()

    def _attach(self, what: str) -> None:
        if self.current is None:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Plagiarism report" if what == "plagiarism" else "Proof")
        if not path:
            return
        name = self.editorial.attach(self.current, Path(path), what)
        if what == "plagiarism":
            self.current.plagiarism.report_file = name
            if not self.plag_date.text().strip():
                self.plag_date.setText(date.today().isoformat())
        else:
            self.current.proof.proof_file = name
            if not self.proof_sent.text().strip():
                self.proof_sent.setText(date.today().isoformat())
        self.save_details()
        self.show_current()

    def add_to_issue(self) -> None:
        sub = self.current
        issue = self.state.issue
        if sub is None:
            return
        if issue is None:
            info(self, "Add to issue", "Open or create the issue first.")
            return
        source = self.editorial.latest_file(sub)
        if source is None:
            info(self, "Add to issue", "This submission has no manuscript file.")
            return
        settings = issue.load()
        if sub.article_id and sub.article_id in settings.article_order:
            info(self, "Add to issue", f"It is already in {settings.label}.")
            return
        if sub.status not in ("Accepted", "Published") and not ask(
                self, "Add to issue", f"{sub.number} is '{sub.status}', not Accepted. Add it anyway?"):
            return
        from ...importers.convert import import_files

        def job(progress):
            progress("Importing the manuscript")
            current = issue.load()
            articles = import_files(issue, current, [source])
            issue.save(current)
            return articles

        def done(articles) -> None:
            if not articles:
                return
            from ...editorial_sync import link, submission_to_article

            article = articles[0]
            if sub.received:
                article.dates["received"] = sub.received
            if sub.decision == "Accepted" and sub.decision_date:
                article.dates["accepted"] = sub.decision_date
            submission_to_article(sub, article)     # the typed title, authors, e-mail and type
            from ...article_sync import details_to_blocks

            details_to_blocks(article)              # ... also in the working copy of the Word file
            issue.save_article(article)
            link(sub, issue, issue.load().label, article.id)
            self.save_register()
            self.state.log("Added to issue", f"{sub.number} → {sub.issue_label}")
            self.state.data_changed.emit()
            self.show_current()
            info(self, "Add to issue", f"{sub.number} was added to {sub.issue_label} as article {article.id}. "
                                       "Check it on the Review screen.")

        self.worker = Worker(job, self)
        self.worker.finished_ok.connect(done)
        self.worker.failed.connect(lambda text: error(self, "Add to issue", text))
        self.worker.start()

    def _article_and_issue(self):
        """The published article of the current submission, if it is in an issue of this journal."""
        sub = self.current
        if sub is None or not sub.article_id:
            return None, None
        for issue_folder in self.state.journal.list_issues():
            settings = issue_folder.load()
            if settings.label == sub.issue_label and sub.article_id in settings.article_order:
                try:
                    return issue_folder.load_article(sub.article_id), settings
                except (OSError, ValueError):
                    return None, None
        return None, None

    def make_letter(self, kind: str) -> None:
        if self.current is None:
            return
        reviewer = None
        if kind == "review_request":
            review = self._selected_review()
            if review is None:
                return
            reviewer = reviewer_by_id(self.register, review.reviewer_id)
        self._letter(kind, reviewer)

    def _letter(self, kind: str, reviewer=None) -> None:
        from ...letters import KINDS, make_letter

        journal_folder = self.state.journal
        journal = journal_folder.load_journal()
        article, issue = self._article_and_issue()
        if kind == "certificate" and article is None:
            info(self, "Certificate", "Add the manuscript to an issue first; the certificate needs the issue "
                                      "and page numbers.")
            return
        sub = self.current
        folder = self.editorial.folder(sub)
        extra = self.extra.toPlainText().strip()

        def job(progress):
            progress(f"Making the {KINDS[kind].lower()}")
            return make_letter(kind, journal, journal_folder.logo_path(journal), folder, submission=sub,
                               reviewer=reviewer, article=article, issue=issue, register=self.register,
                               extra=extra)

        def done(files) -> None:
            self.state.log("Letter made", f"{sub.number}: {KINDS[kind]}")
            if kind == "proof" and not sub.proof.sent:
                sub.proof.sent = date.today().isoformat()
                self.save_register()
            # The letter records the decision in the register too (the status can still be changed).
            before = ("Received", "Under plagiarism check", "Under review", "Revision requested", "Revised")
            new_status = {"revision": "Revision requested", "acceptance": "Accepted"}.get(kind)
            if new_status and sub.status in before and sub.status != new_status:
                sub.status = new_status
                self.save_register()
                self.fill_table()
            self.show_current()
            if files:
                open_file(files[-1])

        self.worker = Worker(job, self)
        self.worker.finished_ok.connect(done)
        self.worker.failed.connect(lambda text: error(self, "Letter", text))
        self.worker.start()
