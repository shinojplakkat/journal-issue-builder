"""Journal settings screen (blueprint M1): every publication detail, editable."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QPixmap
from PySide6.QtWidgets import (QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QPlainTextEdit, QPushButton, QScrollArea, QTableWidget, QTableWidgetItem,
                               QVBoxLayout, QWidget)

from ...settings import issn as issn_check
from ...settings import labels as label_words
from ...settings.models import BoardMember, JournalSettings
from ..common import AppState, ask, combo, heading, info, note, set_combo, mark_clean


class JournalScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.loaded_title = ""
        self.fields: dict[str, QLineEdit] = {}
        self.texts: dict[str, QPlainTextEdit] = {}
        form = QFormLayout()
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        self.warnings: dict[str, QLabel] = {}
        form.addRow(heading("Publication"))
        for key, label in (("title", "Journal title"), ("short_title", "Short title (headers, spine)"),
                           ("abbreviation", "Abbreviation"), ("print_issn", "Print ISSN (p-ISSN)"),
                           ("e_issn", "Online ISSN (e-ISSN)"), ("frequency", "Frequency"),
                           ("doi_prefix", "DOI prefix (optional)"), ("cover_tagline", "Cover tagline")):
            self.fields[key] = QLineEdit()
            if key in ("print_issn", "e_issn"):
                self.fields[key].setPlaceholderText("1234-567X")
                form.addRow(label, self._checked_row(key, portal=True))
            else:
                form.addRow(label, self.fields[key])
        self.issn_labels = combo([("p", "p-ISSN / e-ISSN"), ("words", "Print ISSN / Online ISSN"),
                                  ("brackets", "ISSN (Print) / ISSN (Online)")])
        form.addRow("ISSN labels", self.issn_labels)
        self.language = combo(list(label_words.LANGUAGES.items()))
        form.addRow("Journal language", self.language)
        form.addRow(heading("Publisher"))
        for key, label in (("publisher", "Publisher"), ("address", "Address"), ("website", "Website"),
                           ("email", "Email")):
            self.fields[key] = QLineEdit()
            if key in ("website", "email"):
                form.addRow(label, self._checked_row(key))
            else:
                form.addRow(label, self.fields[key])

        form.addRow(heading("Logo"))
        self.logo_preview = QLabel("No logo")
        self.logo_preview.setFixedHeight(90)
        self.logo_preview.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        choose = QPushButton("Choose logo…")
        choose.clicked.connect(self.choose_logo)
        remove = QPushButton("Remove logo")
        remove.clicked.connect(self.remove_logo)
        logo_row = QHBoxLayout()
        logo_row.addWidget(self.logo_preview, 1)
        logo_row.addWidget(choose)
        logo_row.addWidget(remove)
        form.addRow("Logo image", logo_row)

        form.addRow(heading("Editors"))
        self.fields["editor_in_chief"] = QLineEdit()
        form.addRow("Editor-in-Chief", self.fields["editor_in_chief"])
        self.texts["editors"] = QPlainTextEdit()
        self.texts["editors"].setFixedHeight(70)
        form.addRow("Editors (one per line)", self.texts["editors"])

        self.board = QTableWidget(0, 3)
        self.board.setHorizontalHeaderLabels(["Name", "Role", "Institution"])
        self.board.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.board.setMinimumHeight(140)
        add_member = QPushButton("Add member")
        add_member.clicked.connect(lambda: self.board.insertRow(self.board.rowCount()))
        remove_member = QPushButton("Remove selected")
        remove_member.clicked.connect(self.remove_member)
        buttons = QHBoxLayout()
        buttons.addWidget(add_member)
        buttons.addWidget(remove_member)
        buttons.addStretch()
        board_box = QVBoxLayout()
        board_box.addWidget(self.board)
        board_box.addLayout(buttons)
        form.addRow("Editorial board", board_box)

        form.addRow(heading("Statements"))
        for key, label in (("aims_scope", "Aims and scope"), ("peer_review", "Peer-review statement"),
                           ("copyright_text", "Copyright text"), ("licence", "Licence (used everywhere)"),
                           ("notes_for_authors", "Notes for authors"),
                           ("back_cover_text", "Back cover text (empty = aims and scope)")):
            self.texts[key] = QPlainTextEdit()
            self.texts[key].setFixedHeight(64)
            form.addRow(label, self.texts[key])

        form.addRow(heading("Headings and labels in Malayalam"))
        form.addRow(note("Suggested Malayalam wording is filled in; correct any line as the journal prefers. "
                         "A line left empty prints in English. Malayalam issues use these; mixed issues show "
                         "headings in both languages."))
        keys = list(label_words.LABELS)
        self.labels_table = QTableWidget(len(keys), 2)
        self.labels_table.setHorizontalHeaderLabels(["English", "Malayalam (empty = English)"])
        self.labels_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.labels_table.verticalHeader().setVisible(False)
        self.labels_table.setMinimumHeight(260)
        self.label_keys = keys
        for row, key in enumerate(keys):
            item = QTableWidgetItem(label_words.LABELS[key])
            item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.labels_table.setItem(row, 0, item)
            self.labels_table.setItem(row, 1, QTableWidgetItem(""))
        form.addRow(self.labels_table)
        restore = QPushButton("Restore suggested Malayalam wording")
        restore.setToolTip("Put the program's suggested Malayalam wording back in every line.")
        restore.clicked.connect(lambda: [self.labels_table.item(r, 1).setText(label_words.ML_DEFAULTS.get(k, ""))
                                         for r, k in enumerate(self.label_keys)])
        form.addRow(restore)


        save = QPushButton("Save journal details")
        save.setDefault(True)
        save.clicked.connect(self.save)
        self.folder_label = note("")

        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        inner_layout.addWidget(note("These details appear on the title page, imprint, masthead, covers and in "
                                    "the PDF information. Replace the sample values with your journal's."))
        inner_layout.addLayout(form)
        inner_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)

        bottom = QHBoxLayout()
        bottom.addWidget(self.folder_label, 1)
        bottom.addWidget(save)
        layout = QVBoxLayout(self)
        layout.addWidget(scroll)
        layout.addLayout(bottom)

        state.journal_changed.connect(self.load)

    # ------------------------------------------------------------------ load / save

    def showEvent(self, event) -> None:
        """Always show the latest saved values (another screen may have changed them)."""
        super().showEvent(event)
        from ..common import has_unsaved

        if not has_unsaved(self):
            self.load()

    def load(self) -> None:
        if self.state.journal is None:
            return
        j = self.state.journal.load_journal()
        self.loaded_title = j.title
        from ...settings.models import copyright_statement

        j.copyright_text = copyright_statement(j)       # never show the sample publisher's name
        for key, field in self.fields.items():
            field.setText(str(getattr(j, key)))
        for key, text in self.texts.items():
            value = getattr(j, key)
            text.setPlainText("\n".join(value) if isinstance(value, list) else value)
        self.board.setRowCount(0)
        for member in j.board:
            row = self.board.rowCount()
            self.board.insertRow(row)
            for col, value in enumerate((member.name, member.role, member.institution)):
                self.board.setItem(row, col, QTableWidgetItem(value))
        set_combo(self.issn_labels, getattr(j, "issn_labels", "p") or "p")
        set_combo(self.language, getattr(j, "language", "bilingual") or "bilingual")
        for row, key in enumerate(self.label_keys):
            self.labels_table.item(row, 1).setText(label_words.malayalam(key, j))
        for key in self.warnings:
            self._check(key)
        self.show_logo(j)
        self.folder_label.setText(f"Journal folder: {self.state.journal.root}")
        mark_clean(self)

    def collect(self) -> JournalSettings:
        j = self.state.journal.load_journal()
        for key, field in self.fields.items():
            setattr(j, key, field.text().strip())
        for key, text in self.texts.items():
            value = text.toPlainText().strip()
            if key == "editors":
                setattr(j, key, [line.strip() for line in value.splitlines() if line.strip()])
            else:
                setattr(j, key, value)
        members = []
        for row in range(self.board.rowCount()):
            cells = [(self.board.item(row, c).text().strip() if self.board.item(row, c) else "") for c in range(3)]
            if any(cells):
                members.append(BoardMember(*cells))
        j.board = members
        for key in ("print_issn", "e_issn"):
            value = getattr(j, key)
            if value and not issn_check.problem(value):
                setattr(j, key, issn_check.normalise(value))
        j.issn_labels = self.issn_labels.currentData()
        if j.print_issn.strip() or j.e_issn.strip():
            j.issn_known = True
        j.language = self.language.currentData()
        own = {}
        for row, key in enumerate(self.label_keys):
            item = self.labels_table.item(row, 1)
            own[key] = item.text().strip() if item else ""     # "" = print in English
        j.labels_ml = own
        return j

    def save(self) -> None:
        if self.state.journal is None:
            return
        j = self.collect()
        problems = [w.text() for w in self.warnings.values() if w.text()]
        if problems and not ask(self, "Please check", "\n\n".join(problems) + "\n\nSave anyway?"):
            return
        if self.loaded_title and j.title != self.loaded_title:
            if not ask(self, "Journal title changed",
                       "An ISSN is tied to the journal title. Changing the title may need a new ISSN "
                       "from the ISSN centre.\n\nSave the new title?"):
                return
        self.state.journal.save_journal(j)
        self.loaded_title = j.title
        self.state.data_changed.emit()
        info(self, "Saved", "Journal details saved.")
        mark_clean(self)

    # ------------------------------------------------------------------ checks

    def _checked_row(self, key: str, portal: bool = False) -> QWidget:
        box = QWidget()
        column = QVBoxLayout(box)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(2)
        row = QHBoxLayout()
        row.addWidget(self.fields[key], 1)
        if portal:
            button = QPushButton("Check on ISSN Portal")
            button.setToolTip("Opens the ISSN Portal record in your web browser.")
            button.clicked.connect(lambda: self.open_portal(key))
            row.addWidget(button)
        column.addLayout(row)
        warning = QLabel("")
        warning.setWordWrap(True)
        warning.setStyleSheet("color: #B3261E;")
        warning.hide()
        column.addWidget(warning)
        self.warnings[key] = warning
        self.fields[key].textChanged.connect(lambda _=None: self._check(key))
        return box

    def _check(self, key: str) -> None:
        text = self.fields[key].text()
        if key in ("print_issn", "e_issn"):
            message = issn_check.problem(text)
        else:
            message = issn_check.address_problem("email" if key == "email" else "web", text)
        self.warnings[key].setText(message)
        self.warnings[key].setVisible(bool(message))

    def open_portal(self, key: str) -> None:
        value = self.fields[key].text().strip()
        if not value:
            info(self, "ISSN Portal", "Type the ISSN first.")
            return
        QDesktopServices.openUrl(QUrl(issn_check.portal_url(value)))

    # ------------------------------------------------------------------ logo / board

    def show_logo(self, j: JournalSettings) -> None:
        path = self.state.journal.logo_path(j)
        if path is None:
            self.logo_preview.setText("No logo")
            self.logo_preview.setPixmap(QPixmap())
            return
        pixmap = QPixmap(str(path))
        self.logo_preview.setPixmap(pixmap.scaledToHeight(84, Qt.TransformationMode.SmoothTransformation))

    def choose_logo(self) -> None:
        if self.state.journal is None:
            return
        file, _ = QFileDialog.getOpenFileName(self, "Choose logo", "", "Images (*.png *.jpg *.jpeg)")
        if not file:
            return
        j = self.collect()
        self.state.journal.set_logo(j, Path(file))
        self.state.journal.save_journal(j)
        self.show_logo(j)

    def remove_logo(self) -> None:
        if self.state.journal is None:
            return
        j = self.collect()
        j.logo = ""
        self.state.journal.save_journal(j)
        self.show_logo(j)

    def remove_member(self) -> None:
        rows = sorted({i.row() for i in self.board.selectedIndexes()}, reverse=True)
        for row in rows:
            self.board.removeRow(row)
