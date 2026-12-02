"""Journal template editor with a persistent live page preview."""

from __future__ import annotations

from html import escape
from pathlib import Path
import shutil

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout,
                               QFileDialog, QLabel, QLineEdit, QPushButton, QPlainTextEdit, QScrollArea, QSplitter,
                               QTextBrowser, QVBoxLayout, QWidget)

from ...settings.designs import DESIGNS, palette
from ...settings.models import IssueSettings, JournalSettings, MONTHS
from ..common import AppState, ask, combo, info, int_spin, note, set_combo, spin
from .layout import FONT_PROFILE_LABELS, FONT_PROFILES, PARTS, font_box


JOURNAL_FIELDS = [
    ("title", "Journal title"), ("short_title", "Short title"), ("abbreviation", "Abbreviation"),
    ("publisher", "Publisher"), ("address", "Publisher address"), ("website", "Website"),
    ("email", "Contact email"), ("frequency", "Frequency"),
    ("print_issn", "Print ISSN"), ("e_issn", "Online ISSN"),
    ("editor_in_chief", "Editor-in-Chief"),
]
TEXT_FIELDS = [
    ("cover_tagline", "Cover tagline", 48), ("back_cover_text", "Back cover text", 72),
    ("contents_heading", "Contents heading", 34), ("editorial_heading", "Editorial heading", 34),
    ("aims_scope", "Aims and scope", 64), ("peer_review", "Peer-review statement", 64),
    ("copyright_text", "Copyright text", 55), ("licence", "Licence", 64),
    ("notes_for_authors", "Notes for authors", 64),
]
PAGE_CHOICES = [
    ("front_cover", "Front cover"), ("back_cover", "Back cover"), ("inside_front_cover", "Inside front cover"),
    ("title_page", "Title page"), ("imprint", "Copyright and imprint"), ("masthead", "Editorial board"),
    ("contents", "Contents"), ("article", "Article opening page"),
    ("article_continuation", "Article continuation page"), ("author_index", "Author index"),
    ("aims_scope", "Aims and scope"), ("notes_for_authors", "Notes for authors"),
    ("inside_back_cover", "Inside back cover"),
]


class TemplateScreen(QWidget):
    """Edit the journal's visual system and inspect representative issue pages."""

    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self.loading = False
        self.loaded_title = ""

        self.design = combo([(key, values[0]) for key, values in DESIGNS.items()], "classic")
        self.primary = QLineEdit()
        self.accent = QLineEdit()
        self.primary.setMaxLength(7)
        self.accent.setMaxLength(7)
        self.cover_title_position = combo([("top", "Top"), ("center", "Centre"), ("bottom", "Bottom")], "center")
        self.cover_logo_position = combo([("top_left", "Top left"), ("top_right", "Top right"),
                                          ("middle", "Centre"), ("watermark", "Watermark")], "top_right")
        self.cover_text_alignment = combo([("left", "Left"), ("center", "Centre"), ("right", "Right")], "center")
        self.cover_title_font = font_box("Liberation Sans")
        self.cover_title_color = QLineEdit("#FFFFFF")
        self.cover_logo_x = spin(0, -100, 100, 0.5, 1, " mm", click_only=True)
        self.cover_logo_y = spin(0, -100, 100, 0.5, 1, " mm", click_only=True)
        self.cover_show_tagline = QCheckBox("Show cover tagline")
        self.cover_show_tagline.setChecked(True)
        self.journal_fields: dict[str, QLineEdit] = {}
        self.text_fields: dict[str, QPlainTextEdit] = {}
        self.issue_title = QLineEdit()
        self.issue_text_fields: dict[str, QPlainTextEdit] = {}
        self.volume = int_spin(1, 1, 999)
        self.number = int_spin(1, 1, 999)
        self.month = combo([(month, month) for month in MONTHS], "January")
        self.year = int_spin(2027, 1900, 9999)

        self.page_size = combo([("A3", "A3"), ("A4", "A4"), ("A5", "A5")])
        self.font_profile = combo([("custom", "Custom fonts")] +
                                  [(key, label) for key, label in FONT_PROFILE_LABELS.items()])
        self.body_font = font_box("Liberation Serif")
        self.heading_font = font_box("Liberation Sans")
        self.body_color = QLineEdit("#1F2937")
        self.heading_color = QLineEdit("#17324D")
        self.alignment = combo([("left", "Left"), ("center", "Centre"),
                                ("right", "Right"), ("justify", "Justified")], "justify")
        self.body_pt = spin(11, 5, 40, 0.5, 1, " pt", click_only=True)
        self.title_pt = spin(15, 5, 40, 0.5, 1, " pt", click_only=True)
        self.h1_pt = spin(12, 5, 40, 0.5, 1, " pt", click_only=True)
        self.h2_pt = spin(11, 5, 40, 0.5, 1, " pt", click_only=True)
        self.paragraph_space = spin(0, 0, 48, 0.5, 1, " pt", click_only=True)
        self.margins = {key: spin(18, 0, 80, 0.5, 1, " mm", click_only=True)
                        for key in ("margin_top", "margin_bottom", "margin_inside", "margin_outside")}
        self.header_on = QCheckBox("Show running header")
        self.number_position = combo([("outside", "Outside corner"), ("centre", "Centre")], "outside")
        self.page_on: dict[str, QCheckBox] = {}
        self.cover_image_label = QLabel("No cover picture selected")
        self.cover_image_button = QPushButton("Choose cover picture…")
        self.cover_image_button.clicked.connect(self.choose_cover_image)

        left_content = QWidget()
        left = QVBoxLayout(left_content)
        left.setContentsMargins(8, 8, 8, 8)
        left.addWidget(note("Choose a visual design, edit the details used on journal pages, and see changes on the right."))

        design_box = QGroupBox("Journal template and colors")
        design_form = QFormLayout(design_box)
        design_form.addRow("Template", self.design)
        design_form.addRow("Primary color", self._color_row(self.primary, "Primary"))
        design_form.addRow("Accent color", self._color_row(self.accent, "Accent"))
        design_form.addRow(note("Five complete cover systems are included. Selecting a preset fills the preview and its palette; refine the cover with the controls below."))
        left.addWidget(design_box)

        cover_box = QGroupBox("Cover preset and placement")
        cover_form = QFormLayout(cover_box)
        cover_form.addRow("Title placement", self.cover_title_position)
        cover_form.addRow("Logo placement", self.cover_logo_position)
        cover_form.addRow("Cover title font", self.cover_title_font)
        cover_form.addRow("Cover title color", self._color_row(self.cover_title_color, "Cover title"))
        cover_form.addRow("Text alignment", self.cover_text_alignment)
        cover_form.addRow("Logo horizontal offset", self.cover_logo_x)
        cover_form.addRow("Logo vertical offset", self.cover_logo_y)
        image_row = QHBoxLayout()
        image_row.addWidget(self.cover_image_button)
        image_row.addWidget(self.cover_image_label, 1)
        cover_form.addRow("Cover picture", image_row)
        cover_form.addRow(self.cover_show_tagline)
        left.addWidget(cover_box)

        details_box = QGroupBox("Journal and issue details")
        details_form = QFormLayout(details_box)
        for key, label in JOURNAL_FIELDS:
            field = QLineEdit()
            self.journal_fields[key] = field
            details_form.addRow(label, field)
        for key, label, height in TEXT_FIELDS:
            field = QPlainTextEdit()
            field.setFixedHeight(height)
            self.text_fields[key] = field
            details_form.addRow(label, field)
        self.editors = QPlainTextEdit()
        self.editors.setFixedHeight(66)
        details_form.addRow("Editors (one per line)", self.editors)
        details_form.addRow("Special issue title", self.issue_title)
        for key, label in (("inside_front_cover", "Inside front cover text"),
                           ("inside_back_cover", "Inside back cover text")):
            field = QPlainTextEdit()
            field.setFixedHeight(58)
            self.issue_text_fields[key] = field
            details_form.addRow(label, field)
        issue_row = QHBoxLayout()
        issue_row.addWidget(QLabel("Volume")); issue_row.addWidget(self.volume)
        issue_row.addWidget(QLabel("Issue")); issue_row.addWidget(self.number)
        details_form.addRow("Issue", issue_row)
        date_row = QHBoxLayout()
        date_row.addWidget(self.month, 1); date_row.addWidget(self.year)
        details_form.addRow("Date", date_row)
        left.addWidget(details_box)

        layout_box = QGroupBox("Page layout and typography")
        layout_form = QFormLayout(layout_box)
        layout_form.addRow("Page size", self.page_size)
        layout_form.addRow("Font profile", self.font_profile)
        layout_form.addRow("Body font", self.body_font)
        layout_form.addRow("Heading font", self.heading_font)
        layout_form.addRow("Body color", self._color_row(self.body_color, "Body"))
        layout_form.addRow("Heading color", self._color_row(self.heading_color, "Heading"))
        layout_form.addRow("Body size", self.body_pt)
        layout_form.addRow("Title size", self.title_pt)
        layout_form.addRow("Heading 1 size", self.h1_pt)
        layout_form.addRow("Heading 2 size", self.h2_pt)
        layout_form.addRow("Body alignment", self.alignment)
        layout_form.addRow("Paragraph spacing", self.paragraph_space)
        margins = QGridLayout()
        for i, (key, label) in enumerate((("margin_top", "Top"), ("margin_bottom", "Bottom"),
                                          ("margin_inside", "Inside"), ("margin_outside", "Outside"))):
            margins.addWidget(QLabel(label), i // 2, (i % 2) * 2)
            margins.addWidget(self.margins[key], i // 2, (i % 2) * 2 + 1)
        layout_form.addRow("Margins", margins)
        layout_form.addRow(self.header_on)
        layout_form.addRow("Page number", self.number_position)
        left.addWidget(layout_box)

        parts_box = QGroupBox("Pages included")
        parts_grid = QGridLayout(parts_box)
        for i, (key, label) in enumerate(PARTS):
            if key == "article":
                continue
            check = QCheckBox(label)
            self.page_on[key] = check
            parts_grid.addWidget(check, i // 2, i % 2)
        left.addWidget(parts_box)

        self.save_button = QPushButton("Save template and page settings")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        self.save_status = note("")
        left.addWidget(self.save_button)
        left.addWidget(self.save_status)
        left.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(left_content)
        scroll.setMinimumWidth(380)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.addWidget(QLabel("Live page preview"))
        self.preview_page = combo(PAGE_CHOICES, "front_cover")
        right_layout.addWidget(self.preview_page)
        self.cover_summary = note("")
        right_layout.addWidget(self.cover_summary)
        self.preview = QTextBrowser()
        self.preview.setOpenExternalLinks(False)
        self.preview.setStyleSheet("background: #e7edf4; border: 0;")
        right_layout.addWidget(self.preview, 1)
        right_layout.addWidget(note("Preview updates as you edit. Save to apply the settings to issue exports."))

        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.addWidget(scroll)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([430, 800])
        root = QHBoxLayout(self)
        root.addWidget(splitter)

        self.design.currentIndexChanged.connect(self.apply_template_palette)
        self.font_profile.currentIndexChanged.connect(self.apply_font_profile)
        self.preview_page.currentIndexChanged.connect(self.update_preview)
        for field in (*self.journal_fields.values(), self.primary, self.accent, self.issue_title):
            field.textChanged.connect(self.update_preview)
        for field in self.text_fields.values():
            field.textChanged.connect(self.update_preview)
        self.editors.textChanged.connect(self.update_preview)
        for field in self.issue_text_fields.values():
            field.textChanged.connect(self.update_preview)
        for widget in (self.volume, self.number, self.year, self.body_pt, self.title_pt,
                       self.h1_pt, self.h2_pt, self.paragraph_space, self.cover_logo_x, self.cover_logo_y,
                       *self.margins.values()):
            widget.valueChanged.connect(self.update_preview)
        for widget in (self.page_size, self.month, self.body_font, self.heading_font,
                       self.alignment, self.number_position):
            widget.currentIndexChanged.connect(self.update_preview)
        for widget in (self.cover_title_position, self.cover_logo_position, self.cover_title_font,
                       self.cover_text_alignment):
            widget.currentIndexChanged.connect(self.update_preview)
        for field in (self.cover_title_color, self.body_color, self.heading_color):
            field.textChanged.connect(self.update_preview)
        self.cover_show_tagline.toggled.connect(self.update_preview)
        for field in (self.cover_title_color, self.body_color, self.heading_color):
            field.textChanged.connect(self.update_preview)
        self.header_on.toggled.connect(self.update_preview)
        for box in self.page_on.values():
            box.toggled.connect(self.update_preview)

        state.issue_changed.connect(self.load)
        state.journal_changed.connect(self.load)
        state.data_changed.connect(self.update_preview)
        self.load()

    def _color_row(self, field: QLineEdit, name: str) -> QWidget:
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        choose = QPushButton("Choose…")
        choose.clicked.connect(lambda: self.choose_color(field, name))
        field.textChanged.connect(lambda value, target=field: self._paint_color(target, value))
        layout.addWidget(field, 1)
        layout.addWidget(choose)
        return row

    @staticmethod
    def _paint_color(field: QLineEdit, value: str) -> None:
        if QColor(value).isValid():
            field.setStyleSheet(f"QLineEdit {{ background-color: {value}; }}")

    def choose_color(self, field: QLineEdit, name: str) -> None:
        color = QColorDialog.getColor(QColor(field.text()), self, f"Choose {name.lower()} color")
        if color.isValid():
            field.setText(color.name().upper())

    def choose_cover_image(self) -> None:
        issue = self.state.issue
        if issue is None:
            return
        file, _ = QFileDialog.getOpenFileName(self, "Choose cover picture", "",
                                              "Images (*.png *.jpg *.jpeg *.webp)")
        if not file:
            return
        issue.assets.mkdir(parents=True, exist_ok=True)
        source = Path(file)
        target = issue.assets / ("template_front" + source.suffix.lower())
        shutil.copyfile(source, target)
        settings = issue.load()
        settings.cover.front_image = target.name
        issue.save(settings)
        self.cover_image_label.setText(target.name)
        self.update_preview()

    def apply_template_palette(self, *_args) -> None:
        values = DESIGNS.get(self.design.currentData(), DESIGNS["classic"])
        self.primary.setText(values[1])
        self.accent.setText(values[2])
        cover_defaults = {
            "classic": ("center", "top_right", "center"),
            "geometry": ("top", "top_left", "left"),
            "botanical": ("bottom", "middle", "center"),
            "minimal": ("top", "top_right", "left"),
            "colorblock": ("center", "watermark", "center"),
        }
        position, logo, alignment = cover_defaults.get(self.design.currentData(), cover_defaults["classic"])
        set_combo(self.cover_title_position, position)
        set_combo(self.cover_logo_position, logo)
        set_combo(self.cover_text_alignment, alignment)
        self.update_preview()

    def apply_font_profile(self, *_args) -> None:
        profile = FONT_PROFILES.get(self.font_profile.currentData())
        if profile:
            self.body_font.setCurrentText(profile[0])
            self.heading_font.setCurrentText(profile[1])

    def load(self, *_args) -> None:
        self.loading = True
        journal_folder, issue_folder = self.state.journal, self.state.issue
        self.setEnabled(True)
        journal = journal_folder.load_journal() if journal_folder is not None else JournalSettings()
        self.loaded_title = journal.title
        for key, field in self.journal_fields.items():
            field.setText(str(getattr(journal, key)))
        for key, field in self.text_fields.items():
            field.setPlainText(str(getattr(journal, key)))
        self.editors.setPlainText("\n".join(journal.editors))
        set_combo(self.design, journal.design_template)
        self.primary.setText(journal.design_primary_color)
        self.accent.setText(journal.design_accent_color)
        set_combo(self.cover_title_position, journal.cover_title_position)
        set_combo(self.cover_logo_position, journal.cover_logo_position)
        set_combo(self.cover_text_alignment, journal.cover_text_alignment)
        self.cover_title_font.setCurrentText(journal.cover_title_font)
        self.cover_title_color.setText(getattr(journal, "cover_title_color", "#FFFFFF"))
        self.cover_logo_x.setValue(getattr(journal, "cover_logo_offset_x_mm", 0))
        self.cover_logo_y.setValue(getattr(journal, "cover_logo_offset_y_mm", 0))
        self.cover_show_tagline.setChecked(journal.cover_show_tagline)
        if issue_folder is not None:
            issue = issue_folder.load()
            self.issue_title.setText(issue.title)
            for key, field in self.issue_text_fields.items():
                field.setPlainText(getattr(issue, key))
            self.volume.setValue(issue.volume)
            self.number.setValue(issue.number)
            set_combo(self.month, issue.month)
            self.year.setValue(issue.year)
            layout = issue.layout
            set_combo(self.page_size, layout.page_size)
            self.body_font.setCurrentText(layout.body_font)
            self.heading_font.setCurrentText(layout.heading_font)
            self.body_color.setText(getattr(layout, "body_color", "#1F2937"))
            self.heading_color.setText(getattr(layout, "heading_color", journal.design_primary_color))
            self.body_pt.setValue(layout.body_pt)
            self.title_pt.setValue(layout.title_pt)
            self.h1_pt.setValue(layout.h1_pt)
            self.h2_pt.setValue(layout.h2_pt)
            self.alignment.setCurrentIndex(max(0, self.alignment.findData(layout.paragraph_alignment)))
            self.paragraph_space.setValue(layout.paragraph_space_after_pt)
            for key, box in self.margins.items():
                box.setValue(getattr(layout, key))
            self.header_on.setChecked(layout.header_on)
            set_combo(self.number_position, layout.number_position)
            profile = next((key for key, fonts in FONT_PROFILES.items()
                            if fonts[:2] == (layout.body_font, layout.heading_font)), "custom")
            set_combo(self.font_profile, profile)
            for key, box in self.page_on.items():
                box.setChecked(bool(layout.parts_on.get(key, False)))
            self.cover_image_label.setText(issue.cover.front_image or "No cover picture selected")
        else:
            issue = IssueSettings()
            self.issue_title.setText(issue.title)
            self.volume.setValue(issue.volume)
            self.number.setValue(issue.number)
            set_combo(self.month, issue.month)
            self.year.setValue(issue.year)
            set_combo(self.page_size, issue.layout.page_size)
            self.body_font.setCurrentText(issue.layout.body_font)
            self.heading_font.setCurrentText(issue.layout.heading_font)
            self.body_color.setText(issue.layout.body_color)
            self.heading_color.setText(issue.layout.heading_color)
            self.body_pt.setValue(issue.layout.body_pt)
            self.title_pt.setValue(issue.layout.title_pt)
            self.h1_pt.setValue(issue.layout.h1_pt)
            self.h2_pt.setValue(issue.layout.h2_pt)
            self.alignment.setCurrentIndex(max(0, self.alignment.findData(issue.layout.paragraph_alignment)))
            self.paragraph_space.setValue(issue.layout.paragraph_space_after_pt)
            for key, box in self.margins.items():
                box.setValue(getattr(issue.layout, key))
            self.header_on.setChecked(issue.layout.header_on)
            set_combo(self.number_position, issue.layout.number_position)
            for key, box in self.page_on.items():
                box.setChecked(bool(issue.layout.parts_on.get(key, False)))
            self.cover_image_label.setText("No cover picture selected")
        self.loading = False
        self.update_preview()

    def save(self) -> None:
        if self.loading or self.state.journal is None:
            return
        journal = self.state.journal.load_journal()
        for key, field in self.journal_fields.items():
            setattr(journal, key, field.text().strip())
        for key, field in self.text_fields.items():
            setattr(journal, key, field.toPlainText().strip())
        journal.editors = [line.strip() for line in self.editors.toPlainText().splitlines() if line.strip()]
        journal.design_template = self.design.currentData()
        journal.design_primary_color = self.primary.text().strip()
        journal.design_accent_color = self.accent.text().strip()
        journal.cover_layout = journal.design_template
        journal.cover_title_position = self.cover_title_position.currentData()
        journal.cover_logo_position = self.cover_logo_position.currentData()
        journal.cover_text_alignment = self.cover_text_alignment.currentData()
        journal.cover_title_font = self.cover_title_font.currentText().strip() or journal.cover_title_font
        journal.cover_title_color = self.cover_title_color.text().strip() or journal.cover_title_color
        journal.cover_logo_offset_x_mm = self.cover_logo_x.value()
        journal.cover_logo_offset_y_mm = self.cover_logo_y.value()
        journal.cover_show_tagline = self.cover_show_tagline.isChecked()
        if self.loaded_title and journal.title != self.loaded_title and not ask(
            self, "Journal title changed",
            "An ISSN is tied to the journal title. Changing the title may need a new ISSN from the ISSN centre.\n\nSave the new title?",
        ):
            return
        self.state.journal.save_journal(journal)
        self.loaded_title = journal.title

        if self.state.issue is not None:
            issue = self.state.issue.load()
            issue.title = self.issue_title.text().strip()
            for key, field in self.issue_text_fields.items():
                setattr(issue, key, field.toPlainText().strip())
            issue.volume = self.volume.value()
            issue.number = self.number.value()
            issue.month = self.month.currentData()
            issue.year = self.year.value()
            layout = issue.layout
            layout.page_size = self.page_size.currentData()
            layout.body_font = self.body_font.currentText().strip() or layout.body_font
            layout.heading_font = self.heading_font.currentText().strip() or layout.heading_font
            layout.body_color = self.body_color.text().strip() or layout.body_color
            layout.heading_color = self.heading_color.text().strip() or layout.heading_color
            layout.body_pt = self.body_pt.value()
            layout.title_pt = self.title_pt.value()
            layout.h1_pt = self.h1_pt.value()
            layout.h2_pt = self.h2_pt.value()
            layout.paragraph_alignment = self.alignment.currentData()
            layout.paragraph_space_after_pt = self.paragraph_space.value()
            for key, box in self.margins.items():
                setattr(layout, key, box.value())
            layout.header_on = self.header_on.isChecked()
            layout.number_position = self.number_position.currentData()
            layout.parts_on.update({key: box.isChecked() for key, box in self.page_on.items()})
            issue.pages_up_to_date = False
            self.state.issue.save(issue)
            journal.default_page_size = layout.page_size
            self.state.journal.save_journal(journal)
        self.save_status.setText("Template and page settings saved.")
        self.state.data_changed.emit()

    def update_preview(self, *_args) -> None:
        if self.loading:
            return
        journal_folder, issue_folder = self.state.journal, self.state.issue
        journal = journal_folder.load_journal() if journal_folder is not None else JournalSettings()
        for key, field in self.journal_fields.items():
            setattr(journal, key, field.text())
        for key, field in self.text_fields.items():
            setattr(journal, key, field.toPlainText())
        journal.editors = [line.strip() for line in self.editors.toPlainText().splitlines() if line.strip()]
        journal.design_template = self.design.currentData() or "classic"
        journal.design_primary_color = self.primary.text()
        journal.design_accent_color = self.accent.text()
        journal.cover_layout = journal.design_template
        journal.cover_title_position = self.cover_title_position.currentData() or "center"
        journal.cover_logo_position = self.cover_logo_position.currentData() or "top_right"
        journal.cover_text_alignment = self.cover_text_alignment.currentData() or "center"
        journal.cover_title_font = self.cover_title_font.currentText() or "Liberation Sans"
        journal.cover_title_color = self.cover_title_color.text() or "#FFFFFF"
        journal.cover_logo_offset_x_mm = self.cover_logo_x.value()
        journal.cover_logo_offset_y_mm = self.cover_logo_y.value()
        journal.cover_show_tagline = self.cover_show_tagline.isChecked()
        if issue_folder is not None:
            settings = issue_folder.load()
            settings.title = self.issue_title.text()
            for key, field in self.issue_text_fields.items():
                setattr(settings, key, field.toPlainText())
            settings.volume = self.volume.value()
            settings.number = self.number.value()
            settings.month = self.month.currentData() or "January"
            settings.year = self.year.value()
            settings.layout.page_size = self.page_size.currentData() or settings.layout.page_size
            settings.layout.body_font = self.body_font.currentText() or settings.layout.body_font
            settings.layout.heading_font = self.heading_font.currentText() or settings.layout.heading_font
            settings.layout.body_color = self.body_color.text() or settings.layout.body_color
            settings.layout.heading_color = self.heading_color.text() or settings.layout.heading_color
            settings.layout.body_pt = self.body_pt.value()
            settings.layout.title_pt = self.title_pt.value()
            settings.layout.h1_pt = self.h1_pt.value()
            settings.layout.h2_pt = self.h2_pt.value()
            settings.layout.paragraph_alignment = self.alignment.currentData() or "justify"
            settings.layout.paragraph_space_after_pt = self.paragraph_space.value()
            for key, box in self.margins.items():
                setattr(settings.layout, key, box.value())
            settings.layout.header_on = self.header_on.isChecked()
            settings.layout.number_position = self.number_position.currentData()
            settings.layout.parts_on.update({key: box.isChecked() for key, box in self.page_on.items()})
            articles = issue_folder.load_articles(settings)
        else:
            settings = IssueSettings()
            articles = []
        self.preview.setHtml(self._page_html(journal, settings, articles, journal_folder))

    def _page_html(self, journal, settings, articles, journal_folder) -> str:
        esc = lambda value: escape(str(value or ""))
        selected = self.preview_page.currentData()
        primary, accent, pale = palette(journal)
        if QColor(self.primary.text()).isValid():
            primary = self.primary.text().upper()
        if QColor(self.accent.text()).isValid():
            accent = self.accent.text().upper()
        body_font = esc(self.body_font.currentText() or "Liberation Serif")
        heading_font = esc(self.heading_font.currentText() or body_font)
        body_size = self.body_pt.value()
        title_size = self.title_pt.value()
        h1_size = self.h1_pt.value()
        alignment = self.alignment.currentData() or "justify"
        body_color = self.body_color.text().strip() or "#1F2937"
        heading_color = self.heading_color.text().strip() or primary
        volume = settings.volume if settings else 2
        number = settings.number if settings else 1
        month = settings.month if settings else "January"
        year = settings.year if settings else 2027
        issue_title = (settings.title if settings else "") or "Current issue"
        contents_heading = journal.contents_heading or "Contents"
        board_heading = journal.editorial_heading or "Editorial Board"

        decorations = {
            "classic": f"border:2px double {accent}; border-top:10px solid {primary};",
            "geometry": f"border-left:12px solid {accent}; border-top:20px solid {primary};",
            "botanical": f"border:2px solid {primary}; outline:5px solid {pale};",
            "minimal": f"border-top:3px solid {primary}; border-bottom:1px solid {accent};",
            "colorblock": f"border-top:18px solid {primary}; border-left:16px solid {accent};",
        }
        decoration = decorations.get(journal.design_template, decorations["classic"])
        cover_position = getattr(journal, "cover_title_position", "center")
        cover_alignment = getattr(journal, "cover_text_alignment", "center")
        cover_font = esc(getattr(journal, "cover_title_font", heading_font) or heading_font)
        cover_title_color = getattr(journal, "cover_title_color", "#FFFFFF") or "#FFFFFF"
        cover_logo_position = getattr(journal, "cover_logo_position", "top_right")
        logo_x = getattr(journal, "cover_logo_offset_x_mm", 0)
        logo_y = getattr(journal, "cover_logo_offset_y_mm", 0)
        articles_text = []
        for article in articles:
            if getattr(article, "include", True):
                authors = getattr(article, "author_names", "") or ""
                title = getattr(article, "title", "") or getattr(article, "source_name", "Untitled article")
                articles_text.append((title, authors))
        if not articles_text:
            articles_text = [("Memory, Culture and the Archive", "A. Author"),
                             ("Poetics and Social Memory", "B. Researcher")]
        page_parts = (settings.layout.parts_on if settings else {})
        enabled = page_parts.get(selected, True)
        logo = journal_folder.logo_path(journal) if journal_folder is not None else None
        logo_html = (f"<img src='{logo.resolve().as_uri()}' style='max-width:100px; max-height:65px;'>"
                     if logo and logo.is_file() and selected in ("front_cover", "title_page") else "")
        article_rows = "".join(f"<li><b>{esc(title)}</b><br><small>{esc(authors)}</small></li>"
                                for title, authors in articles_text)
        if selected == "front_cover":
            page_bg, fg = primary, "#ffffff"
            logo_class = f"logo {cover_logo_position}"
            cover_style = ""
            if self.state.issue is not None and getattr(settings.cover, "front_image", ""):
                image_path = self.state.issue.assets / settings.cover.front_image
                if image_path.is_file():
                    cover_style = f"background-image:url('{image_path.resolve().as_uri()}');background-size:cover;background-position:center;"
            tagline = (f"<p class='tagline'>{esc(journal.cover_tagline or 'A journal of research and ideas')}</p>"
                       if getattr(journal, "cover_show_tagline", True) else "")
            contents = (f"<div class='{logo_class}' style='transform:translate({logo_x * 3.78:.1f}px,{logo_y * 3.78:.1f}px)'>{logo_html or '✦'}</div><div class='cover-title {cover_position}'>"
                        f"<h1>{esc(journal.title)}</h1>{tagline}</div>"
                        f"<div class='issue'>{esc(issue_title)}<br>Volume {volume} · Issue {number}<br>{esc(month)} {year}</div>"
                        f"<div class='publisher'>{esc(journal.publisher)}</div>")
        elif selected == "back_cover":
            page_bg, fg = pale, "#1f2937"
            contents = (f"<h2>{esc(journal.title)}</h2><div class='rule'></div>"
                        f"<p>{esc(journal.back_cover_text or journal.aims_scope)}</p>"
                        f"<p><b>Submit your work</b><br>{esc(journal.website)}<br>{esc(journal.email)}</p>"
                        f"<div class='publisher'>{esc(journal.publisher)}</div>")
        elif selected == "inside_front_cover":
            page_bg, fg = "#ffffff", "#1f2937"
            contents = f"<div class='inside-note'>{esc(self.issue_text_fields['inside_front_cover'].toPlainText()) or 'Inside front cover notes or advertising'}</div>"
        elif selected == "title_page":
            page_bg, fg = "#ffffff", "#1f2937"
            issn = " · ".join(x for x in (f"Print ISSN {journal.print_issn}" if journal.print_issn else "",
                                            f"Online ISSN {journal.e_issn}" if journal.e_issn else "") if x)
            contents = (f"<div class='logo'>{logo_html}</div><h1>{esc(journal.title)}</h1>"
                        f"<h2>{esc(settings.title if settings else issue_title)}</h2>"
                        f"<p>{esc(journal.cover_tagline)}</p><p>Volume {volume} · Issue {number} · {esc(month)} {year}</p>"
                        f"<p>{esc(issn)}</p><div class='publisher'>{esc(journal.publisher)}</div>")
        elif selected == "imprint":
            page_bg, fg = "#ffffff", "#1f2937"
            contents = (f"<h2>{esc(journal.title)}</h2><p>{esc(journal.frequency)} journal · Volume {volume} · Issue {number}</p>"
                        f"<p><b>Publisher</b><br>{esc(journal.publisher)}<br>{esc(journal.address)}</p>"
                        f"<p><b>Contact</b><br>{esc(journal.website)}<br>{esc(journal.email)}</p>"
                        f"<p>{esc(journal.copyright_text)}</p><p>{esc(journal.licence)}</p>")
        elif selected == "masthead":
            page_bg, fg = "#ffffff", "#1f2937"
            board = "".join(f"<li>{esc(person.name)} — {esc(person.role)} · {esc(person.institution)}</li>"
                            for person in journal.board)
            editors = "".join(f"<li>{esc(name)} — Editor</li>" for name in journal.editors)
            contents = (f"<h2>{esc(journal.title)}</h2><h3>{esc(board_heading)}</h3><ul>"
                        f"<li><b>{esc(journal.editor_in_chief)}</b> — Editor-in-Chief</li>{editors}{board}</ul>")
        elif selected == "contents":
            page_bg, fg = "#ffffff", "#1f2937"
            contents = (f"<h2>{esc(contents_heading)}</h2><p>Volume {volume} · Issue {number} · {esc(month)} {year}</p>"
                        f"<ol>{article_rows}</ol>")
        elif selected in ("article", "article_continuation"):
            page_bg, fg = "#ffffff", "#1f2937"
            if selected == "article":
                contents = (f"<h2>{esc(articles_text[0][0])}</h2><p class='byline'>{esc(articles_text[0][1])}</p>"
                            f"<h3>Abstract</h3><p>{' '.join(['Research explores the relation between memory, culture and literary form.'] * 4)}</p>"
                            "<h3>Introduction</h3><p>Article text appears in the selected body font, size and alignment. "
                            "This sample shows the opening page of a research article.</p>")
            else:
                contents = (f"<h2>Introduction</h2><p>{' '.join(['Article text continues here with the selected type size, margins and line spacing.'] * 8)}</p>"
                            "<h3>Discussion</h3><p>Further paragraphs continue across the page.</p>")
        elif selected == "author_index":
            page_bg, fg = "#ffffff", "#1f2937"
            authors = sorted({author.strip() for _title, names in articles_text for author in names.split(",") if author.strip()})
            contents = "<h2>Author Index</h2><ul>" + "".join(f"<li>{esc(author)} · 1, 13</li>" for author in authors) + "</ul>"
        elif selected == "aims_scope":
            page_bg, fg = "#ffffff", "#1f2937"
            contents = f"<h2>Aims and Scope</h2><p>{esc(journal.aims_scope)}</p>"
        elif selected == "notes_for_authors":
            page_bg, fg = "#ffffff", "#1f2937"
            contents = f"<h2>Notes for Authors</h2><p>{esc(journal.notes_for_authors)}</p>"
        else:
            page_bg, fg = "#ffffff", "#1f2937"
            contents = f"<div class='inside-note'>{esc(self.issue_text_fields['inside_back_cover'].toPlainText()) or 'Inside back cover notes or advertising'}</div>"

        header = (f"<div class='running-header'>{esc(journal.short_title)}<span>{esc(issue_title)}</span></div>"
                  if self.header_on.isChecked() and selected not in
                  ("front_cover", "back_cover", "title_page", "inside_front_cover") else "")
        page_number = ("<div class='page-number'>1</div>" if selected not in
                       ("front_cover", "back_cover", "title_page", "inside_front_cover") else "")
        hidden = "" if enabled else "<div class='status'>This page is turned off in Pages included.</div>"
        margin_top = max(12, min(46, int(self.margins["margin_top"].value() * 1.25)))
        margin_bottom = max(12, min(46, int(self.margins["margin_bottom"].value() * 1.25)))
        margin_inside = max(14, min(48, int(self.margins["margin_inside"].value() * 1.25)))
        margin_outside = max(12, min(46, int(self.margins["margin_outside"].value() * 1.25)))
        is_cover = selected in ("front_cover", "back_cover")
        title_color = cover_title_color if selected == "front_cover" else heading_color
        page_text_color = fg if is_cover else body_color
        accent_rule = f"<div class='accent-rule' style='background:{accent}'></div>"
        html = (
            "<html><body style='background:#e7edf4;margin:8px;'>"
            f"<article style='box-sizing:border-box;width:320px;min-height:455px;margin:auto;position:relative;"
            f"padding:{margin_top}px {margin_outside}px {margin_bottom}px {margin_inside}px;"
            f"background:{page_bg};color:{page_text_color};{cover_style if selected == 'front_cover' else ''}{decoration}box-shadow:0 2px 9px #9aa8b8;"
            f"font-family:{body_font};font-size:{self.body_pt.value()}pt;line-height:1.42;text-align:{self.alignment.currentData()};'>"
            "<style>h1,h2,h3{font-family:" + heading_font + ";color:" + title_color + ";}"
            f"h1{{font-size:{title_size}pt;text-align:center;line-height:1.15}}"
            f"h2{{font-size:{h1_size}pt;text-align:center;margin:18px 0 12px}}"
            f"h3{{font-size:{self.h2_pt.value()}pt;text-align:left;margin:14px 0 5px}}"
            f"p,li{{margin-bottom:{self.paragraph_space.value()+5}pt}}"
            ".logo{text-align:center;margin:16px 0 20px;font-size:24pt;color:"
            + ("#ffffff" if selected == "front_cover" else primary) + ";}"
            f".logo.top_left{{text-align:left}}.logo.top_right{{text-align:right}}.logo.middle,.logo.watermark{{text-align:center}}"
            f".logo.watermark{{opacity:.22;margin:80px 0 -30px}}"
            f".cover-title{{text-align:{cover_alignment};font-family:{cover_font};color:{cover_title_color}}}.cover-title.top{{margin-top:10px}}"
            f".cover-title.center{{margin-top:70px}}.cover-title.bottom{{margin-top:160px}}"
            f".cover-title h1{{text-align:{cover_alignment}}}.tagline{{text-align:{cover_alignment};color:{accent};font-style:italic;margin-top:32px}}"
            ".issue,.publisher{text-align:center;margin-top:28px}.publisher{font-size:.9em}"
            ".rule,.accent-rule{height:4px;margin:14px auto;width:48%}"
            ".running-header{font-size:7pt;border-bottom:1px solid #cbd5e1;padding-bottom:6px;margin-bottom:18px}"
            ".running-header span{float:right}.byline{text-align:center;font-style:italic}"
            ".inside-note{margin:80px 14px;text-align:center;color:#64748b}.page-number{position:absolute;bottom:10px;right:16px;font-size:8pt}"
            ".status{color:#a16207;font-size:8pt;border:1px dashed #d97706;padding:4px}"
            "ol,ul{padding-left:20px}small{color:#64748b}</style>"
            f"{hidden}{header}{accent_rule if selected not in ('front_cover','back_cover') else ''}{contents}{page_number}"
            "</article></body></html>"
        )
        if selected == "front_cover":
            self.cover_summary.setText(
                f"Preset: {DESIGNS.get(journal.design_template, DESIGNS['classic'])[0]}  ·  "
                f"Title: {cover_position}  ·  Logo: {cover_logo_position}  ·  "
                f"Font: {getattr(journal, 'cover_title_font', heading_font)}"
            )
        else:
            self.cover_summary.setText("Select Front cover to edit and preview the complete cover preset.")
        return html
