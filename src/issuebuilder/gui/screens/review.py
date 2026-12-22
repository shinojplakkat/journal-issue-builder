"""Review screen (blueprint M5): check and correct the label of every paragraph."""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import datetime

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QPushButton, QPlainTextEdit, QScrollArea, QSplitter,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ...analyzer.blocks import fill_details
from ...analyzer.rules import LABELS, LOW_CONFIDENCE
from ...builder.article import article_pdf_path, build_articles
from ...importers.convert import article_text_path, prepare_pdf_text
from ...settings.models import MODE_JOURNAL, Block
from ..dialogs.review_references import ReferenceReviewDialog
from ..common import AppState, ClickOnlyComboBox, Worker, ask, combo, error, info, note, open_file, set_combo
from .issue import ArticleDialog, STATUS_LABELS

LABEL_NAMES = {
    "title": "Title", "subtitle": "Subtitle", "author": "Author", "orcid": "ORCID", "email": "Email",
    "institution": "Institution", "abstract": "Abstract", "keywords": "Keywords", "heading1": "Heading 1",
    "heading2": "Heading 2", "body": "Body text", "references": "References", "other": "Other section",
    "ignore": "Ignore (leave out)",
}


def confidence_colour(confidence: float, confirmed: bool) -> QColor:
    if confirmed:
        return QColor("#e8f5e9")       # green: checked by the editor
    if confidence < LOW_CONFIDENCE:
        return QColor("#ffe0b2")       # orange: please check
    if confidence < 0.8:
        return QColor("#fff9c4")       # yellow: probably right
    return QColor("#ffffff")


class PreviewPageLabel(QLabel):
    """A rendered PDF page that reports clicks in page-relative coordinates."""

    clicked = Signal(int, float, float)

    def __init__(self, page_index: int, parent=None):
        super().__init__(parent)
        self.page_index = page_index
        self.setAlignment(Qt.AlignmentFlag.AlignHCenter)

    def mousePressEvent(self, event) -> None:
        pixmap = self.pixmap()
        if event.button() == Qt.MouseButton.LeftButton and pixmap is not None and not pixmap.isNull():
            left = (self.width() - pixmap.width()) / 2
            top = (self.height() - pixmap.height()) / 2
            x = event.position().x() - left
            y = event.position().y() - top
            if 0 <= x <= pixmap.width() and 0 <= y <= pixmap.height():
                self.clicked.emit(self.page_index, x / pixmap.width(), y / pixmap.height())
        super().mousePressEvent(event)


class ReviewScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.article = None
        self.worker: Worker | None = None
        self.pdf_worker: Worker | None = None
        self.loading = False
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(600)
        self.preview_timer.timeout.connect(self.update_preview)
        self._preview_page_pixmaps: list[tuple[QLabel, QPixmap]] = []
        self._preview_highlights: dict[int, list[tuple[int, float, float, float, float]]] = {}
        self._selected_preview_rows: set[int] = set()

        self.picker = ClickOnlyComboBox()
        self.picker.currentIndexChanged.connect(self.pick)
        self.status = combo(list(STATUS_LABELS.items()))
        self.status.currentIndexChanged.connect(self.status_changed)
        self.original_button = QPushButton("Open original as submitted")
        self.original_button.setToolTip("The author's file exactly as received. Corrections are made only in the "
                                        "working copy, never in this file.")
        self.original_button.clicked.connect(self.open_original)
        self.details_button = QPushButton("Edit title and authors…")
        self.details_button.setToolTip("Correct the title and authors; the paragraphs below, the Issue screen "
                                       "and Submissions follow.")
        self.details_button.clicked.connect(self.edit_article_details)
        self.references_button = QPushButton("Check / format references…")
        self.references_button.setToolTip("Look up reference metadata online and apply approved MLA 9 entries")
        self.references_button.clicked.connect(self.review_references)
        top = QHBoxLayout()
        top.addWidget(QLabel("Article"))
        top.addWidget(self.picker, 1)
        top.addWidget(QLabel("Status"))
        top.addWidget(self.status)
        top.addWidget(self.details_button)
        top.addWidget(self.original_button)
        top.addWidget(self.references_button)

        self.pdf_step1 = QPushButton("Step 1: OCR / extract and map layout")
        self.pdf_step1.clicked.connect(self.prepare_selected_pdf)
        self.pdf_open_draft = QPushButton("Open extracted draft")
        self.pdf_open_draft.clicked.connect(self.open_extracted_draft)
        self.pdf_step2 = QPushButton("Step 2: Apply issue style")
        self.pdf_step2.clicked.connect(self.apply_issue_style_to_pdf)
        self.pdf_ocr_languages = QLineEdit("eng")
        self.pdf_ocr_languages.setMaximumWidth(130)
        self.pdf_ocr_languages.setPlaceholderText("eng+mal")
        self.pdf_info = note("")
        self.pdf_workflow = QWidget()
        pdf_workflow_layout = QVBoxLayout(self.pdf_workflow)
        pdf_workflow_layout.setContentsMargins(0, 0, 0, 0)
        pdf_buttons = QHBoxLayout()
        pdf_buttons.addWidget(self.pdf_step1)
        pdf_buttons.addWidget(self.pdf_open_draft)
        pdf_buttons.addWidget(self.pdf_step2)
        pdf_buttons.addWidget(QLabel("OCR language(s)"))
        pdf_buttons.addWidget(self.pdf_ocr_languages)
        pdf_workflow_layout.addLayout(pdf_buttons)
        pdf_workflow_layout.addWidget(self.pdf_info)
        self.pdf_workflow.setVisible(False)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Label", "Confidence", "Text"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 145)
        self.table.setColumnWidth(1, 100)
        self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.itemSelectionChanged.connect(self.preview_selection_changed)

        self.quick = combo([(l, LABEL_NAMES[l]) for l in LABELS])
        self.uncertain = QLabel("")
        self.next_uncertain = QPushButton("Next uncertain row")
        self.next_uncertain.clicked.connect(self.go_to_next_uncertain)
        set_selected = QPushButton("Set label for selected rows")
        set_selected.clicked.connect(self.set_selected)
        apply = QPushButton("Update article details from labels")
        apply.setToolTip("Fill title, authors, abstract and keywords from the labels")
        apply.clicked.connect(self.apply_labels)
        merge = QPushButton("Merge selected blocks")
        merge.clicked.connect(self.merge_selected)
        edit = QPushButton("Edit / split selected…")
        edit.clicked.connect(self.edit_selected)
        history = QPushButton("Correction history")
        history.clicked.connect(self.show_correction_history)
        actions = QVBoxLayout()
        edit_row = QHBoxLayout()
        edit_row.addWidget(self.quick, 1)
        edit_row.addWidget(set_selected)
        merge_row = QHBoxLayout()
        merge_row.addWidget(merge)
        merge_row.addWidget(edit)
        uncertain_row = QHBoxLayout()
        uncertain_row.addWidget(self.next_uncertain)
        uncertain_row.addWidget(self.uncertain, 1)
        finish_row = QHBoxLayout()
        finish_row.addWidget(history)
        apply.setText("Update details")
        finish_row.addWidget(apply)
        actions.addLayout(edit_row)
        actions.addLayout(merge_row)
        actions.addLayout(uncertain_row)
        actions.addLayout(finish_row)

        left = QWidget()
        left.setMinimumWidth(0)
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.addWidget(note("Each paragraph has a label. Orange rows are uncertain: please check them. "
                                   "Changes are saved at once. Green rows were checked by you."))
        left_layout.addWidget(self.table, 1)
        left_layout.addLayout(actions)

        self.preview_button = QPushButton("Update preview")
        self.preview_button.clicked.connect(self.update_preview)
        self.preview_info = note("Select a block to highlight it in the preview. Edits refresh the preview automatically.")
        self.pages = QVBoxLayout()
        pages_widget = QWidget()
        pages_widget.setLayout(self.pages)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(pages_widget)
        self.preview_scroll = scroll
        right = QWidget()
        right.setMinimumWidth(0)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.addWidget(self.preview_button)
        right_layout.addWidget(self.preview_info)
        right_layout.addWidget(scroll, 1)

        splitter = QSplitter()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setOrientation(Qt.Orientation.Horizontal)
        splitter.setChildrenCollapsible(False)
        splitter.setHandleWidth(8)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([1, 1])
        splitter.splitterMoved.connect(lambda *_: QTimer.singleShot(0, self._resize_preview_pages))

        layout = QVBoxLayout(self)
        layout.addLayout(top)
        layout.addWidget(self.pdf_workflow)
        layout.addWidget(splitter, 1)

        # Keyboard shortcuts for the most common labels.
        for key, label in (
            ("Ctrl+1", "title"),
            ("Ctrl+2", "author"),
            ("Ctrl+3", "institution"),
            ("Ctrl+4", "abstract"),
            ("Ctrl+5", "keywords"),
            ("Ctrl+6", "heading1"),
            ("Ctrl+7", "heading2"),
            ("Ctrl+8", "body"),
            ("Ctrl+9", "references"),
            ("Ctrl+0", "ignore"),
        ):
            shortcut = QShortcut(key, self)
            shortcut.activated.connect(lambda l=label: self._quick_label(l))

        state.issue_changed.connect(self.load)
        state.data_changed.connect(self.load)

    # ------------------------------------------------------------------ loading

    def load(self) -> None:
        issue = self.state.issue
        self.setEnabled(issue is not None)
        current = self.article.id if self.article else None
        self.loading = True
        self.picker.clear()
        if issue is None:
            self.loading = False
            return
        for a in issue.load_articles():
            if a.import_status == "ok":
                self.picker.addItem(f"{a.id}  {a.title[:70] or a.source_name}", a.id)
        self.loading = False
        index = self.picker.findData(current) if current else 0
        self.picker.setCurrentIndex(max(index, 0))
        self.pick()

    def pick(self) -> None:
        if self.loading:
            return
        article_id = self.picker.currentData()
        self.clear_preview()
        self.preview_timer.stop()
        if article_id is None or self.state.issue is None:
            self.article = None
            self.table.setRowCount(0)
            self.details_button.setEnabled(False)
            self.original_button.setEnabled(False)
            self.references_button.setEnabled(False)
            self.pdf_workflow.setVisible(False)
            return
        self.article = self.state.issue.load_article(article_id)
        self.details_button.setEnabled(self.article is not None)
        self.original_button.setEnabled(self.article is not None and bool(self.article.source_file))
        self.references_button.setEnabled(self.article is not None)
        self.loading = True
        set_combo(self.status, self.article.review_status)
        self.loading = False
        self.fill_table()
        if self.article.source_kind == "pdf":
            self.pdf_workflow.setVisible(True)
            self.pdf_step1.setEnabled(not (self.pdf_worker is not None and self.pdf_worker.isRunning()))
            self.pdf_step1.setText("Step 1: OCR and extract" if self.article.pdf_text_status == "ocr_required"
                                   else "Step 1: Extract text and layout")
            self.pdf_ocr_languages.setText(self.state.issue.load().layout.ocr_languages or "eng")
            self.pdf_ocr_languages.setEnabled(self.article.pdf_text_status == "ocr_required")
            self.pdf_open_draft.setEnabled(bool(self.article.extracted_file))
            self.pdf_step2.setEnabled(bool(self.article.extracted_file) and self.article.mode != MODE_JOURNAL)
            if self.article.pdf_text_status == "ocr_required":
                message = ("Scanned PDF detected. Step 1 will OCR this article only, then reconstruct its text and "
                           "approximate page layout. OCR requires OCRmyPDF and Tesseract to be installed. "
                           "The submitted PDF remains unchanged.")
            elif self.article.extracted_file:
                message = ("Stage 1 complete. Open and compare the extracted layout draft with the original PDF. "
                           "Then use Step 2 to create the issue-styled version.")
            else:
                message = ("Searchable PDF detected. Step 1 will extract its text and approximate page layout; "
                           "OCR is not needed for this article.")
            self.pdf_info.setText(message)
            self.preview_info.setText("PDF articles remain unchanged until you apply the extracted text in Step 2.")
        else:
            self.pdf_workflow.setVisible(False)

    def prepare_selected_pdf(self) -> None:
        if self.article is None or self.state.issue is None or self.article.source_kind != "pdf":
            return
        if self.pdf_worker is not None and self.pdf_worker.isRunning():
            return
        if self.article.extracted_file and not ask(
            self, "Rebuild extracted draft?",
            "This will replace the extracted DOCX draft. Any manual edits in that draft will be lost. Continue?",
        ):
            return
        issue = self.state.issue
        article_id = self.article.id
        settings = issue.load()
        settings.layout.ocr_languages = self.pdf_ocr_languages.text().strip() or "eng"
        issue.save(settings)

        def job(progress):
            return prepare_pdf_text(issue, settings, issue.load_article(article_id), progress)

        self.pdf_step1.setEnabled(False)
        self.pdf_info.setText("Preparing PDF text and layout…")
        self.pdf_worker = Worker(job, self)
        self.pdf_worker.progress.connect(self.pdf_info.setText)
        self.pdf_worker.finished_ok.connect(self.pdf_prepared)
        self.pdf_worker.failed.connect(self.pdf_prepare_failed)
        self.pdf_worker.start()

    def pdf_prepared(self, article) -> None:
        if self.state.issue is not None:
            settings = self.state.issue.load()
            settings.pages_up_to_date = False
            self.state.issue.save(settings)
        self.article = article
        self.state.data_changed.emit()
        self.pdf_step1.setEnabled(True)
        self.pdf_open_draft.setEnabled(True)
        self.pdf_step2.setEnabled(article.mode != MODE_JOURNAL)
        self.pdf_info.setText("Stage 1 complete. Review the reconstructed layout and restore any marked figures or tables.")
        self.fill_table()

    def pdf_prepare_failed(self, text: str) -> None:
        self.pdf_step1.setEnabled(True)
        self.pdf_info.setText("PDF preparation did not complete. The original PDF is unchanged.")
        error(self, "PDF text preparation", text)

    def open_extracted_draft(self) -> None:
        if self.article is None or self.state.issue is None or not self.article.extracted_file:
            return
        open_file(self.state.issue.path / self.article.extracted_file)

    def apply_issue_style_to_pdf(self) -> None:
        if self.article is None or self.state.issue is None or not self.article.extracted_file:
            return
        self.article.mode = MODE_JOURNAL
        self.state.issue.save_article(self.article)
        settings = self.state.issue.load()
        settings.pages_up_to_date = False
        self.state.issue.save(settings)
        self.state.data_changed.emit()
        self.pdf_step2.setEnabled(False)
        self.preview_info.setText("Issue style selected. Update preview to inspect the reflowed article.")

    def edit_article_details(self) -> None:
        if self.article is None or self.state.issue is None:
            return
        dialog = ArticleDialog(self, self.article, self.state.issue, self.state.journal)
        if dialog.exec():
            from ...article_sync import details_to_blocks
            from ...editorial_sync import article_saved

            edited = dialog.apply()
            details_to_blocks(edited)                # the paragraphs below follow the corrected details
            self.state.issue.save_article(edited)
            self._pages_changed()
            try:
                article_saved(self.state.journal, self.state.issue, edited)
            except Exception as problem:
                self.state.message.emit(f"The submission record was not updated: {problem}")
            self.state.log("Edited article details", edited.title[:80])
            self.state.data_changed.emit()
        elif dialog.restored:
            self.state.log("Restored an earlier version", self.article.title[:80])
            self.state.data_changed.emit()

    def fill_table(self) -> None:
        self.loading = True
        self.table.setEnabled(self.article.source_kind == "word" or bool(self.article.extracted_file))
        self.table.setRowCount(0)
        uncertain_rows = 0
        for row, block in enumerate(self.article.blocks):
            self.table.insertRow(row)
            box = combo([(l, LABEL_NAMES[l]) for l in LABELS], block.label)
            box.currentIndexChanged.connect(lambda _=0, r=row, b=box: self.label_changed(r, b.currentData()))
            box.setMaximumHeight(28)
            wrap = QWidget()
            wrap_layout = QVBoxLayout(wrap)
            wrap_layout.setContentsMargins(0, 0, 0, 0)
            wrap_layout.addWidget(box)
            wrap_layout.addStretch()
            self.table.setCellWidget(row, 0, wrap)
            sure = QTableWidgetItem("✓" if block.confirmed else f"{int(block.confidence * 100)}%")
            shown = block.text if len(block.text) < 600 else block.text[:600] + " …"
            text = QTableWidgetItem(shown)
            text.setToolTip(block.text)
            colour = QBrush(confidence_colour(block.confidence, block.confirmed))
            sure.setBackground(colour)
            text.setBackground(colour)
            self.table.setItem(row, 1, sure)
            self.table.setItem(row, 2, text)
            if not block.confirmed and block.confidence < LOW_CONFIDENCE:
                uncertain_rows += 1
        self.table.resizeRowsToContents()
        self.uncertain.setText(f"{uncertain_rows} uncertain" if uncertain_rows else "")
        self.next_uncertain.setEnabled(bool(uncertain_rows))
        self.loading = False

    def _quick_label(self, label: str) -> None:
        set_combo(self.quick, label)
        self.set_selected()

    def go_to_next_uncertain(self) -> None:
        if self.article is None:
            return
        start = self.table.currentRow() + 1 if self.table.currentRow() >= 0 else 0
        rows = list(range(start, self.table.rowCount())) + list(range(0, start))
        for row in rows:
            block = self.article.blocks[row]
            if not block.confirmed and block.confidence < LOW_CONFIDENCE:
                self.table.selectRow(row)
                self.table.scrollToItem(self.table.item(row, 2))
                return

    # ------------------------------------------------------------------ editing

    def review_references(self) -> None:
        if self.article is None:
            return
        style = self.state.journal.load_journal().reference_style if self.state.journal else "mla9"
        dialog = ReferenceReviewDialog(self.article, self.save, self, style=style)
        dialog.exec()
        if dialog.saved_changes:
            self.fill_table()
            self.preview_timer.start()

    def save(self) -> None:
        self.state.issue.save_article(self.article)

    def label_changed(self, row: int, label: str) -> None:
        if self.loading or self.article is None:
            return
        block = self.article.blocks[row]
        previous = block.label
        block.label = label
        block.confirmed = True
        if previous != label:
            self._record_correction("Changed label", f"{previous} → {label}; {block.text[:120]}")
        self.save()
        colour = QBrush(confidence_colour(block.confidence, True))
        for col in (1, 2):
            self.table.item(row, col).setBackground(colour)
        self.table.item(row, 1).setText("✓")
        self.preview_timer.start()

    def set_selected(self) -> None:
        if self.article is None:
            return
        label = self.quick.currentData()
        for row in sorted({i.row() for i in self.table.selectedIndexes()}):
            wrapper = self.table.cellWidget(row, 0)
            if wrapper is None or wrapper.layout() is None:
                continue
            box = wrapper.layout().itemAt(0).widget()
            if isinstance(box, QComboBox):
                set_combo(box, label)  # triggers label_changed
        self.save()

    def _record_correction(self, action: str, details: str) -> None:
        if self.article is None:
            return
        self.article.correction_log.append({
            "time": datetime.now().astimezone().isoformat(timespec="seconds"),
            "action": action,
            "details": details,
        })

    def _pages_changed(self) -> None:
        settings = self.state.issue.load()
        settings.pages_up_to_date = False
        self.state.issue.save(settings)

    def _front_text_changed(self, labels) -> None:
        """Title, subtitle or author paragraphs were corrected: the details and the register follow."""
        from ...article_sync import FRONT, blocks_to_details
        from ...editorial_sync import article_saved

        if self.article is None or not any(label in FRONT for label in labels):
            return
        if blocks_to_details(self.article):
            self.save()
            try:
                article_saved(self.state.journal, self.state.issue, self.article)
            except Exception as problem:
                self.state.message.emit(f"The submission record was not updated: {problem}")
            self.state.message.emit("Title and authors updated on the Issue screen and in Submissions too")
            self.state.data_changed.emit()

    def open_original(self) -> None:
        if self.article is None or self.state.issue is None:
            return
        path = self.state.issue.path / self.article.source_file if self.article.source_file else None
        if path is None or not path.is_file():
            info(self, "Original file", "The original file of this article was not found in the issue folder.")
            return
        open_file(path)

    def merge_selected(self) -> None:
        if self.article is None or not (self.article.source_kind == "word" or self.article.extracted_file):
            return
        rows = sorted({index.row() for index in self.table.selectedIndexes()})
        if len(rows) < 2 or rows != list(range(rows[0], rows[-1] + 1)):
            info(self, "Merge blocks", "Select two or more adjacent blocks from a Word article.")
            return
        selected = self.article.blocks[rows[0]:rows[-1] + 1]
        source_indices = []
        for block in selected:
            for index in (block.source_indices or [block.i]):
                if index not in source_indices:
                    source_indices.append(index)
        merged = Block(i=selected[0].i, text="\n\n".join(block.text for block in selected),
                       label=selected[0].label, confidence=min(block.confidence for block in selected),
                       confirmed=True, source_indices=source_indices)
        self._record_correction("Merged blocks", f"{len(selected)} blocks into: {merged.text[:160]}")
        self.article.blocks[rows[0]:rows[-1] + 1] = [merged]
        self.save()
        self._pages_changed()
        self._front_text_changed([block.label for block in selected])
        self.fill_table()
        self.table.selectRow(rows[0])
        self.preview_timer.start()

    def edit_selected(self) -> None:
        if self.article is None or not (self.article.source_kind == "word" or self.article.extracted_file):
            return
        rows = sorted({index.row() for index in self.table.selectedIndexes()})
        if len(rows) != 1:
            info(self, "Edit block", "Select one block to edit or split.")
            return
        row = rows[0]
        block = self.article.blocks[row]
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit or split block")
        dialog.resize(720, 520)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Edit the text, then put a blank line between logical parts. "
                                "Each part can have a different label below.\n"
                                "Formatting inside edited text is replaced with the journal style."))
        editor = QPlainTextEdit(block.text)
        layout.addWidget(editor, 1)

        split_lines = QCheckBox("Split every non-empty line (useful for a PDF title, byline, and abstract)")
        layout.addWidget(split_lines)

        parts_table = QTableWidget(0, 2)
        parts_table.setHorizontalHeaderLabels(["Label for part", "Text preview"])
        parts_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        parts_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        parts_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        parts_table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        layout.addWidget(parts_table, 1)

        def get_parts() -> list[str]:
            text = editor.toPlainText().strip()
            if split_lines.isChecked():
                return [line.strip() for line in text.splitlines() if line.strip()]
            return [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]

        def refresh_parts() -> None:
            old_labels = []
            for row in range(parts_table.rowCount()):
                wrapper = parts_table.cellWidget(row, 0)
                if wrapper is not None and wrapper.layout() is not None:
                    box = wrapper.layout().itemAt(0).widget()
                    if isinstance(box, QComboBox):
                        old_labels.append(box.currentData())
            parts = get_parts()
            parts_table.setRowCount(0)
            for part_row, part in enumerate(parts):
                parts_table.insertRow(part_row)
                label_box = combo([(label, LABEL_NAMES[label]) for label in LABELS],
                                  old_labels[part_row] if part_row < len(old_labels) else block.label)
                label_box.setMaximumHeight(28)
                wrapper = QWidget()
                wrapper_layout = QVBoxLayout(wrapper)
                wrapper_layout.setContentsMargins(0, 0, 0, 0)
                wrapper_layout.addWidget(label_box)
                parts_table.setCellWidget(part_row, 0, wrapper)
                parts_item = QTableWidgetItem(part)
                parts_item.setToolTip(part)
                parts_table.setItem(part_row, 1, parts_item)
            parts_table.resizeRowsToContents()

        editor.textChanged.connect(refresh_parts)
        split_lines.toggled.connect(refresh_parts)
        refresh_parts()
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if not dialog.exec():
            return
        parts = get_parts()
        if not parts:
            return
        indices = block.source_indices or [block.i]
        labels = []
        for part_row in range(parts_table.rowCount()):
            wrapper = parts_table.cellWidget(part_row, 0)
            box = wrapper.layout().itemAt(0).widget() if wrapper and wrapper.layout() else None
            labels.append(box.currentData() if isinstance(box, QComboBox) else block.label)
        replacements = [Block(i=block.i, text=part, label=labels[part_row], confidence=block.confidence,
                              confirmed=True, source_indices=list(indices))
                       for part_row, part in enumerate(parts)]
        action = "Split block" if len(parts) > 1 else "Edited block"
        label_summary = ", ".join(f"{LABEL_NAMES.get(label, label)}: {part[:70]}"
                                  for label, part in zip(labels, parts))
        self._record_correction(action, f"{block.text[:100]} → {label_summary[:180]}")
        self.article.blocks[row:row + 1] = replacements
        self.save()
        self._pages_changed()
        self._front_text_changed([block.label] + labels)
        self.fill_table()
        self.table.selectRow(row)
        self.preview_timer.start()

    def show_correction_history(self) -> None:
        if self.article is None:
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Correction history")
        dialog.resize(640, 420)
        layout = QVBoxLayout(dialog)
        history = QPlainTextEdit()
        history.setReadOnly(True)
        lines = [f"{item.get('time', '')}  {item.get('action', '')}\n{item.get('details', '')}"
                 for item in self.article.correction_log]
        history.setPlainText("\n\n".join(lines) or "No corrections recorded yet.")
        layout.addWidget(history, 1)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(dialog.reject)
        close.accepted.connect(dialog.accept)
        layout.addWidget(close)
        dialog.exec()

    def status_changed(self) -> None:
        if self.loading or self.article is None:
            return
        self.article.review_status = self.status.currentData()
        self.save()
        self.state.data_changed.emit()

    def apply_labels(self) -> None:
        if self.article is None or not (self.article.source_kind == "word" or self.article.extracted_file):
            return
        if not ask(self, "Replace the article details?",
                   "The title, subtitle, authors, abstract and keywords will be read again from the labelled "
                   "paragraphs below. Details typed or corrected by hand (for example ORCID iDs, e-mails and "
                   "affiliations) are replaced.\n\nContinue?"):
            return
        fill_details(self.article, article_text_path(self.state.issue, self.article))
        self.save()
        try:
            from ...editorial_sync import article_saved

            article_saved(self.state.journal, self.state.issue, self.article)
        except Exception:
            pass
        info(self, "Details updated",
             f"Title: {self.article.title}\nAuthors: {self.article.author_names or '(none)'}\n"
             f"Keywords: {', '.join(self.article.keywords) or '(none)'}\n\n"
             "Check them with 'Edit title and authors…' above.")
        self.state.data_changed.emit()

    # ------------------------------------------------------------------ preview

    def clear_preview(self) -> None:
        while self.pages.count():
            widget = self.pages.takeAt(0).widget()
            if widget is not None:
                widget.deleteLater()
        self._preview_page_pixmaps.clear()
        self._preview_highlights.clear()
        self._selected_preview_rows.clear()

    def update_preview(self) -> None:
        if self.article is None or self.state.issue is None:
            return
        if self.worker is not None and self.worker.isRunning():
            return
        issue, article_id = self.state.issue, self.article.id
        preview_width = max(220, min(1000, self.preview_scroll.viewport().width() - 36))

        def job(progress):
            settings = issue.load()
            article = issue.load_article(article_id)
            problems = build_articles(issue, [article], settings.layout, progress)
            if problems:
                raise RuntimeError("\n".join(problems))
            pdf_path = article_pdf_path(issue, article_id)
            return (render_pages(pdf_path, width_px=preview_width),
                    locate_block_regions(pdf_path, article.blocks))

        self.preview_button.setEnabled(False)
        self.preview_info.setText("Laying out the article…")
        self.worker = Worker(job, self)
        self.worker.finished_ok.connect(self.show_pages)
        self.worker.failed.connect(self.preview_failed)
        self.worker.start()

    def preview_failed(self, text: str) -> None:
        self.preview_button.setEnabled(True)
        self.preview_info.setText("The preview could not be made.")
        error(self, "Preview", text)

    def show_pages(self, result) -> None:
        images, highlights = result
        self.preview_button.setEnabled(True)
        self.clear_preview()
        self._preview_highlights = highlights
        self.preview_info.setText(f"Preview updated: {len(images)} page(s).")
        for n, data in enumerate(images, 1):
            pixmap = QPixmap()
            pixmap.loadFromData(data, "PNG")
            label = PreviewPageLabel(n - 1)
            self._preview_page_pixmaps.append((label, pixmap))
            label.clicked.connect(self.preview_page_clicked)
            label.setStyleSheet("border: 1px solid #999; background: white;")
            caption = QLabel(f"Page {n}")
            caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.pages.addWidget(label)
            self.pages.addWidget(caption)
        self.pages.addStretch()
        self._resize_preview_pages()
        self.preview_selection_changed()

    def preview_selection_changed(self) -> None:
        self._selected_preview_rows = {index.row() for index in self.table.selectionModel().selectedRows()}
        if self._selected_preview_rows and not self._preview_page_pixmaps:
            if self.worker is None or not self.worker.isRunning():
                self.update_preview()
            return
        self._resize_preview_pages()
        selected_pages = sorted({page for row in self._selected_preview_rows
                                 for page, *_rect in self._preview_highlights.get(row, [])})
        if selected_pages and selected_pages[0] < len(self._preview_page_pixmaps):
            label = self._preview_page_pixmaps[selected_pages[0]][0]
            self.preview_scroll.ensureWidgetVisible(label, 0, 12)

    def preview_page_clicked(self, page: int, x: float, y: float) -> None:
        """Select the Review row whose text occupies the clicked PDF position."""
        matches = []
        for row, regions in self._preview_highlights.items():
            for region_page, x0, top, x1, bottom in regions:
                if (region_page == page and x0 - 0.003 <= x <= x1 + 0.003
                        and top - 0.004 <= y <= bottom + 0.004):
                    matches.append(row)
                    break
        if not matches:
            return
        row = min(matches)
        self.table.selectRow(row)
        item = self.table.item(row, 2)
        if item is not None:
            self.table.scrollToItem(item)

    def _resize_preview_pages(self) -> None:
        if not self._preview_page_pixmaps:
            return
        width = max(180, self.preview_scroll.viewport().width() - 36)
        for page_index, (label, source) in enumerate(self._preview_page_pixmaps):
            painted = source.copy()
            painter = QPainter(painted)
            painter.setPen(QPen(QColor(210, 112, 0, 220), 2))
            painter.setBrush(QColor(255, 213, 79, 95))
            for row in self._selected_preview_rows:
                for page, x0, top, x1, bottom in self._preview_highlights.get(row, []):
                    if page == page_index:
                        painter.drawRect(QRectF(x0 * source.width(), top * source.height(),
                                               max(1, (x1 - x0) * source.width()),
                                               max(1, (bottom - top) * source.height())))
            painter.end()
            label.setPixmap(painted.scaledToWidth(width, Qt.TransformationMode.SmoothTransformation))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._resize_preview_pages)


def render_pages(pdf_path, max_pages: int = 40, width_px: int = 420) -> list[bytes]:
    """Page pictures for the preview (pypdfium2, no external program needed)."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(pdf_path))
    images = []
    try:
        for index in range(min(len(pdf), max_pages)):
            page = pdf[index]
            scale = width_px / page.get_width()
            image = page.render(scale=scale).to_pil()
            buffer = io.BytesIO()
            image.save(buffer, "PNG")
            images.append(buffer.getvalue())
    finally:
        pdf.close()
    return images


def locate_block_regions(pdf_path, blocks) -> dict[int, list[tuple[int, float, float, float, float]]]:
    """Map reviewed block text to normalized rectangles in the laid-out PDF."""
    import pdfplumber

    def tokens(text: str) -> list[str]:
        normalized = unicodedata.normalize("NFKC", text).casefold()
        return re.findall(r"\w+", normalized)

    def find_phrase(page_text: str, phrase: str) -> int:
        match = re.search(r"(?<!\w)" + re.escape(phrase) + r"(?!\w)", page_text)
        return match.start() if match else -1

    regions: dict[int, list[tuple[int, float, float, float, float]]] = {}
    with pdfplumber.open(pdf_path) as pdf:
        page_data = []
        for page in pdf.pages:
            words = page.extract_words()
            entries = []
            for word in words:
                for token in tokens(word["text"]):
                    entries.append((token, word))
            page_text = " ".join(token for token, _word in entries)
            page_data.append((page, entries, page_text))

        for row, block in enumerate(blocks):
            target_tokens = tokens(block.text)
            if not target_tokens:
                continue
            full_phrase = " ".join(target_tokens)
            hits: list[tuple[int, list[dict]]] = []
            for page_index, (_page, entries, page_text) in enumerate(page_data):
                start = find_phrase(page_text, full_phrase)
                if start >= 0:
                    finish = start + len(full_phrase)
                    token_spans = []
                    cursor = 0
                    for token, word in entries:
                        token_end = cursor + len(token)
                        if token_end > start and cursor < finish:
                            token_spans.append(word)
                        cursor = token_end + 1
                    hits.append((page_index, token_spans))

            # A changed quote, ligature or OCR token can prevent an exact full
            # match. In that case locate several distinctive chunks so the
            # selected paragraph still has a useful visual cue.
            if not hits:
                chunk_size = min(8, len(target_tokens))
                stride = max(1, chunk_size - 2)
                for page_index, (_page, entries, page_text) in enumerate(page_data):
                    page_words: list[dict] = []
                    matched_tokens = 0
                    for offset in range(0, len(target_tokens), stride):
                        chunk = target_tokens[offset:offset + chunk_size]
                        if len(chunk) < min(4, chunk_size):
                            continue
                        start = find_phrase(page_text, " ".join(chunk))
                        if start < 0:
                            continue
                        finish = start + len(" ".join(chunk))
                        cursor = 0
                        for token, word in entries:
                            token_end = cursor + len(token)
                            if token_end > start and cursor < finish:
                                page_words.append(word)
                                matched_tokens += 1
                            cursor = token_end + 1
                    if matched_tokens >= min(4, len(target_tokens)):
                        hits.append((page_index, page_words))

            for page_index, matched_words in hits:
                page = page_data[page_index][0]
                # Combine matched words on the same text line into one band.
                lines: list[list[dict]] = []
                for word in sorted(matched_words, key=lambda item: (item["top"], item["x0"])):
                    if lines and abs(word["top"] - lines[-1][0]["top"]) <= 2.5:
                        lines[-1].append(word)
                    else:
                        lines.append([word])
                for line in lines:
                    regions.setdefault(row, []).append((
                        page_index,
                        min(word["x0"] for word in line) / page.width,
                        min(word["top"] for word in line) / page.height,
                        max(word["x1"] for word in line) / page.width,
                        max(word["bottom"] for word in line) / page.height,
                    ))
    return regions
