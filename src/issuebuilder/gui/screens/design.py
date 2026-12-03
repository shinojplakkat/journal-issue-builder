"""Design screen: choose a complete journal template and see the real pages.

The preview is made by the same code as the export, so what is shown here is
what the PDF will look like.
"""

from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QFormLayout, QFrame, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QRadioButton, QScrollArea, QToolButton,
                               QVBoxLayout, QWidget)

from ...preview import PAGES, build_preview
from ...references import STYLES
from ...settings.defaults import PAGE_SIZE_CHOICES
from ...settings.templates import TEMPLATES, apply_template, sample_cover_art, sample_logo
from ..common import AppState, Worker, ask, combo, error, note, set_combo
from .layout import font_box


def _swatch(colours: list[str]) -> QLabel:
    """Three small colour blocks showing a template's palette."""
    from PySide6.QtGui import QPainter

    pixmap = QPixmap(3 * 22 + 4, 14)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    for k, colour in enumerate(colours):
        painter.fillRect(k * 24, 0, 22, 14, QColor(colour))
    painter.end()
    label = QLabel()
    label.setPixmap(pixmap)
    return label


class DesignScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.worker: Worker | None = None
        self.images: dict[str, bytes] = {}
        self.loading = False

        # ---------------------------------------------------------------- left: choices
        template_box = QGroupBox("Template")
        template_layout = QVBoxLayout(template_box)
        self.choice = QButtonGroup(self)
        self.radios: dict[str, QRadioButton] = {}
        for t in TEMPLATES.values():
            radio = QRadioButton(t.name)
            radio.setStyleSheet("font-weight: 600;")
            self.radios[t.key] = radio
            self.choice.addButton(radio)
            row = QHBoxLayout()
            row.addWidget(radio)
            row.addStretch()
            row.addWidget(_swatch([t.primary, t.accent, t.pale]))
            template_layout.addLayout(row)
            description = note(t.description)
            description.setContentsMargins(22, 0, 0, 6)
            template_layout.addWidget(description)
        self.keep_details = QCheckBox("Keep my journal details (change the design only)")
        self.keep_details.setChecked(True)
        self.apply_button = QPushButton("Apply template")
        self.apply_button.clicked.connect(self.apply)
        template_layout.addWidget(self.keep_details)
        template_layout.addWidget(note("Untick to fill in the template's sample journal details, logo and "
                                       "cover picture, then edit them on the Journal screen."))
        template_layout.addWidget(self.apply_button)

        adjust_box = QGroupBox("Adjust")
        form = QFormLayout(adjust_box)
        self.page_size = combo(PAGE_SIZE_CHOICES)
        self.columns = combo([("1", "One column"), ("2", "Two columns")])
        self.body_font = font_box("Liberation Serif")
        self.heading_font = font_box("Liberation Sans")
        self.primary = QPushButton()
        self.accent = QPushButton()
        for button in (self.primary, self.accent):
            button.clicked.connect(lambda _=False, b=button: self.pick_colour(b))
        self.reference_style = combo(list(STYLES.items()))
        form.addRow("Page size", self.page_size)
        form.addRow("Text columns", self.columns)
        form.addRow("Body font", self.body_font)
        form.addRow("Headings font", self.heading_font)
        form.addRow("Main colour", self.primary)
        form.addRow("Accent colour", self.accent)
        form.addRow("Reference style", self.reference_style)
        self.save_button = QPushButton("Save changes")
        self.save_button.clicked.connect(self.save)
        form.addRow(self.save_button)
        form.addRow(note("Type sizes, margins and headers: Layout screen. Cover pictures and printing: "
                         "Cover and print screen."))

        left_content = QWidget()
        left = QVBoxLayout(left_content)
        left.setContentsMargins(0, 0, 6, 0)
        left.addWidget(template_box)
        left.addWidget(adjust_box)
        left.addStretch()
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setWidget(left_content)
        left_scroll.setFixedWidth(430)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # ---------------------------------------------------------------- right: real preview
        page_row = QHBoxLayout()
        self.page_group = QButtonGroup(self)
        self.page_buttons: dict[str, QToolButton] = {}
        for key, label in PAGES:
            button = QToolButton()
            button.setText(label.replace("Article: ", "Article, "))
            button.setCheckable(True)
            button.clicked.connect(lambda _=False, k=key: self.show_page(k))
            self.page_group.addButton(button)
            self.page_buttons[key] = button
            page_row.addWidget(button)
        page_row.addStretch()
        self.refresh_button = QPushButton("Update preview")
        self.refresh_button.setMinimumWidth(140)
        self.refresh_button.clicked.connect(self.update_preview)
        self.status = note("The preview is made by the real export, with the issue's first articles "
                           "(or sample articles when the issue has none).")
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop)
        picture_scroll = QScrollArea()
        picture_scroll.setWidgetResizable(True)
        picture_scroll.setWidget(self.picture)
        picture_scroll.setFrameShape(QFrame.Shape.NoFrame)
        status_row = QHBoxLayout()
        status_row.addWidget(self.status, 1)
        status_row.addWidget(self.refresh_button)
        right = QVBoxLayout()
        right.addLayout(page_row)
        right.addLayout(status_row)
        right.addWidget(picture_scroll, 1)

        layout = QHBoxLayout(self)
        layout.addWidget(left_scroll)
        layout.addLayout(right, 1)
        self.page_buttons["front_cover"].setChecked(True)
        self.current_page = "front_cover"
        state.journal_changed.connect(self.load)
        state.issue_changed.connect(self.load)

    # ------------------------------------------------------------------ loading and saving

    def _set_colour(self, button: QPushButton, value: str) -> None:
        button.setProperty("colour", value)
        button.setText(value)
        text = "#000000" if QColor(value).lightness() > 150 else "#FFFFFF"
        button.setStyleSheet(f"background:{value}; color:{text};")

    def pick_colour(self, button: QPushButton) -> None:
        chosen = QColorDialog.getColor(QColor(button.property("colour") or "#1F3A5F"), self)
        if chosen.isValid():
            self._set_colour(button, chosen.name().upper())

    def load(self, *_args) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        self.setEnabled(journal_folder is not None)
        if journal_folder is None:
            return
        self.loading = True
        journal = journal_folder.load_journal()
        radio = self.radios.get(journal.design_template) or self.radios["classic"]
        radio.setChecked(True)
        self._set_colour(self.primary, journal.design_primary_color)
        self._set_colour(self.accent, journal.design_accent_color)
        set_combo(self.reference_style, journal.reference_style)
        if issue_folder is not None:
            layout = issue_folder.load().layout
            set_combo(self.page_size, layout.page_size)
            set_combo(self.columns, str(layout.columns))
            self.body_font.setCurrentText(layout.body_font)
            self.heading_font.setCurrentText(layout.heading_font)
        self.loading = False
        self.images = {}
        self.picture.clear()
        self.status.setText("Press 'Update preview' to see the pages.")

    def selected_template(self) -> str:
        for key, radio in self.radios.items():
            if radio.isChecked():
                return key
        return "classic"

    def apply(self) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        if journal_folder is None:
            return
        key = self.selected_template()
        keep = self.keep_details.isChecked()
        if not keep and not ask(self, "Replace journal details",
                                f"Apply '{TEMPLATES[key].name}' and replace the journal details (title, ISSNs, "
                                "publisher, editors, logo and texts) with its sample details?\n\n"
                                "You can edit them afterwards on the Journal screen."):
            return
        journal = journal_folder.load_journal()
        settings = issue_folder.load() if issue_folder is not None else None
        apply_template(key, journal, settings, keep_details=keep)
        if not keep:
            logo = sample_logo(key, Path(tempfile.mkdtemp()) / "logo.png")
            journal_folder.set_logo(journal, logo)
            shutil.rmtree(logo.parent, ignore_errors=True)
        if settings is not None and (not keep or not settings.cover.front_image):
            art = sample_cover_art(key, issue_folder.assets / f"cover_{key}.jpg")
            settings.cover.front_image = art.name
        journal_folder.save_journal(journal)
        if settings is not None:
            issue_folder.save(settings)
        self.state.journal_changed.emit()
        self.state.data_changed.emit()
        self.update_preview()

    def save(self) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        if journal_folder is None or self.loading:
            return
        journal = journal_folder.load_journal()
        journal.design_primary_color = self.primary.property("colour") or journal.design_primary_color
        journal.design_accent_color = self.accent.property("colour") or journal.design_accent_color
        journal.reference_style = self.reference_style.currentData() or journal.reference_style
        journal_folder.save_journal(journal)
        if issue_folder is not None:
            settings = issue_folder.load()
            layout = settings.layout
            if self.page_size.currentData() and layout.page_size != self.page_size.currentData():
                layout.page_size = self.page_size.currentData()
                layout.print_arrangement = "binding"   # a booklet choice was for the old size
            layout.columns = int(self.columns.currentData() or 1)
            layout.body_font = self.body_font.currentText().strip() or layout.body_font
            layout.heading_font = self.heading_font.currentText().strip() or layout.heading_font
            settings.pages_up_to_date = False
            issue_folder.save(settings)
        self.state.data_changed.emit()
        self.update_preview()

    # ------------------------------------------------------------------ preview

    def update_preview(self) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        if journal_folder is None or issue_folder is None:
            self.status.setText("Create an issue first to see the preview.")
            return
        if self.worker is not None and self.worker.isRunning():
            return
        work = issue_folder.work / "_preview"
        self.refresh_button.setEnabled(False)
        self.status.setText("Making the preview with LibreOffice…")
        self.worker = Worker(lambda progress: build_preview(journal_folder, issue_folder, work, progress), self)
        self.worker.progress.connect(self.status.setText)
        self.worker.finished_ok.connect(self.preview_ready)
        self.worker.failed.connect(self.preview_failed)
        self.worker.start()

    def preview_ready(self, images: dict) -> None:
        self.refresh_button.setEnabled(True)
        self.images = images
        self.status.setText("This is how the exported PDF will look.")
        self.show_page(self.current_page)

    def preview_failed(self, text: str) -> None:
        self.refresh_button.setEnabled(True)
        self.status.setText("The preview could not be made.")
        error(self, "Preview", text)

    def show_page(self, key: str) -> None:
        self.current_page = key
        self.page_buttons[key].setChecked(True)
        data = self.images.get(key)
        if not data:
            self.picture.setText("This page is not part of the issue." if self.images else "")
            return
        pixmap = QPixmap()
        pixmap.loadFromData(data, "PNG")
        self.picture.setPixmap(pixmap)
