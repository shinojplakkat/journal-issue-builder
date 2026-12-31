"""Cover and print screen (blueprint M9, M10)."""

from __future__ import annotations

import shutil
import math
from pathlib import Path

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QFileDialog, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QStackedWidget,
                               QVBoxLayout, QWidget)

from ...cover.spine import wrap_size
from ...cover.logo import TOP_LOGO_MAX_HEIGHT, TOP_LOGO_TOP_INSET
from ...cover.wrap import physical
from ...settings.models import GLUE, STAPLE, PrintSettings
from ...settings.designs import cover_colors, palette
from ..common import AppState, combo, info, int_spin, note, set_combo, spin, mark_clean

PATTERN_LABELS = {
    "solid": "Solid color", "diagonal": "Diagonal stripes", "striped": "Horizontal stripes",
    "dots": "Dot pattern", "grid": "Grid pattern", "squares": "Squares", "rugged": "Rugged texture",
    "bauhaus": "Bauhaus geometry", "swiss_grid": "Swiss grid", "tessellation": "Tessellation / mosaic",
    "chevron": "Chevron / herringbone", "guilloche": "Guilloché linework", "millefleur": "Millefleur",
    "chinoiserie": "Chinoiserie / Toile de Jouy", "foliage": "Foliage / herbarium",
    "arts_crafts": "Arts and Crafts", "marbled": "Marbled paper", "damask": "Damask / brocade",
    "art_nouveau": "Art Nouveau", "art_deco": "Art Deco", "paisley": "Paisley / filigree",
}


def _paint_cover_pattern(painter: QPainter, width: int, height: int, pattern: str) -> None:
    """Draw an approximate on-screen sample of a print vector pattern."""
    painter.setPen(QPen(QColor(255, 255, 255, 105), 1.5))
    step = 30
    if pattern == "diagonal":
        for x in range(-height, width, 18):
            painter.drawLine(x, height, x + height, 0)
    elif pattern == "dots":
        painter.setBrush(QColor(255, 255, 255, 100))
        for x in range(10, width, 16):
            for y in range(10, height, 16):
                painter.drawEllipse(x, y, 3, 3)
    elif pattern in ("grid", "swiss_grid"):
        spacing = 16 if pattern == "grid" else step
        for x in range(0, width, spacing):
            painter.drawLine(x, 0, x, height)
        for y in range(0, height, spacing):
            painter.drawLine(0, y, width, y)
        if pattern == "swiss_grid":
            painter.fillRect(0, height // 3, width // 3, 24, QColor(230, 57, 70, 150))
    elif pattern == "striped":
        for y in range(0, height, 18):
            painter.drawLine(0, y, width, y)
    elif pattern == "squares":
        for x in range(0, width, 24):
            for y in range(0, height, 24):
                if (x // 24 + y // 24) % 2 == 0:
                    painter.fillRect(x, y, 12, 12, QColor(255, 255, 255, 55))
    elif pattern == "rugged":
        for y in range(0, height, 12):
            for x in range(-8, width, 24):
                shift = (x // 24 + y // 12) % 5
                painter.drawLine(x + shift, y, x + 18 + shift, y + 8)
    elif pattern == "bauhaus":
        palette = [QColor(230, 57, 70, 175), QColor(244, 196, 48, 175), QColor(36, 99, 166, 175)]
        for row, y in enumerate(range(0, height + step, step)):
            for col, x in enumerate(range(0, width + step, step)):
                painter.setBrush(palette[(row + col) % 3])
                shape = (row + col) % 3
                if shape == 0:
                    painter.drawEllipse(x + 3, y + 3, step - 6, step - 6)
                elif shape == 1:
                    path = QPainterPath(); path.moveTo(x + step/2, y + 2); path.lineTo(x + step - 2, y + step - 2); path.lineTo(x + 2, y + step - 2); path.closeSubpath()
                    painter.drawPath(path)
                else:
                    painter.fillRect(x + 4, y + 4, step - 8, step - 8, palette[(row + col) % 3])
        painter.setBrush(Qt.BrushStyle.NoBrush)
    elif pattern == "tessellation":
        for row, y in enumerate(range(0, height + step, 26)):
            for x in range(-step + (row % 2) * 14, width + step, 28):
                path = QPainterPath()
                for i in range(6):
                    px, py = x + 14 + 14*math.cos(i*math.pi/3), y + 13 + 13*math.sin(i*math.pi/3)
                    (path.moveTo if i == 0 else path.lineTo)(px, py)
                path.closeSubpath(); painter.drawPath(path)
    elif pattern in ("chevron", "arts_crafts"):
        for y in range(-step, height + step, step):
            path = QPainterPath(); path.moveTo(0, y)
            for x in range(0, width + step, step):
                path.lineTo(x + step/2, y + step/2); path.lineTo(x + step, y)
            painter.drawPath(path)
            if pattern == "arts_crafts":
                for x in range(8, width, step):
                    painter.drawEllipse(x, y + 7, 6, 10)
                    painter.drawEllipse(x + 10, y + 15, 6, 10)
    elif pattern in ("guilloche", "marbled"):
        count = 6 if pattern == "guilloche" else 12
        for row in range(count):
            path = QPainterPath()
            for i in range(101):
                x = width * i / 100
                y = row * height / count + math.sin(i * (.3 if pattern == "guilloche" else .14) + row) * 7
                (path.moveTo if i == 0 else path.lineTo)(x, y)
            painter.drawPath(path)
    elif pattern in ("millefleur", "damask"):
        spacing = 18 if pattern == "millefleur" else step
        for y in range(0, height, spacing):
            for x in range(0, width, spacing):
                radius = 3 if pattern == "millefleur" else 8
                for i in range(5):
                    a = i * 2 * math.pi / 5
                    painter.drawEllipse(int(x + math.cos(a)*radius), int(y + math.sin(a)*radius), radius, radius)
                painter.drawEllipse(x, y, 3, 3)
                if pattern == "damask":
                    painter.drawEllipse(x - radius, y - radius, radius * 2, radius * 2)
    elif pattern == "chinoiserie":
        for y in range(10, height, 68):
            for x in range(8, width, 68):
                painter.drawLine(x, y + 20, x + 48, y + 20)
                painter.drawLine(x + 24, y + 20, x + 24, y + 48)
                painter.drawEllipse(x + 6, y + 4, 18, 18)
                painter.drawEllipse(x + 28, y + 8, 14, 14)
                painter.drawArc(x + 30, y + 20, 24, 18, 0, 180 * 16)
    elif pattern in ("foliage", "art_nouveau"):
        for x in range(8, width + step, step):
            path = QPainterPath(); path.moveTo(x, 0)
            path.cubicTo(x - 12, height*.3, x + 18, height*.68, x, height)
            painter.drawPath(path)
            for y in range(10, height, step):
                painter.drawEllipse(x - 11, y - 7, 12, 7)
                painter.drawEllipse(x + 1, y + 4, 12, 7)
                if pattern == "art_nouveau":
                    painter.drawEllipse(x - 4, y - 14, 9, 9)
    elif pattern == "art_deco":
        for x in range(step // 2, width + step, step):
            for ring in range(1, 6):
                inset = ring * 3
                painter.drawArc(x - step//2 + inset, height - step + inset,
                                step - inset*2, step*2 - inset*2, 20*16, 140*16)
            painter.drawLine(x, height, x - 18, 0); painter.drawLine(x, height, x + 18, 0)
    elif pattern == "paisley":
        for y in range(8, height, step):
            for x in range(8, width, step):
                path = QPainterPath(); path.moveTo(x, y + 11)
                path.cubicTo(x + 20, y + 5, x + 13, y - 12, x + 1, y - 7)
                path.cubicTo(x - 9, y - 3, x - 7, y + 6, x, y + 11)
                painter.drawPath(path)


class ImagePicker(QWidget):
    def __init__(self, title: str, on_change):
        super().__init__()
        self.on_change = on_change
        self.image_path = None
        self.background = "#17324d"
        self.preview = QLabel("")
        self.preview.setFixedSize(190, 260)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setWordWrap(True)
        self.preview.setStyleSheet("border: 1px solid #aaa;")
        self.caption = QLabel("")
        self.caption.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.caption.setStyleSheet("color: #475569; font-weight: 600;")
        self.source = combo([("generated", "Create in software"), ("image", "Use an image")])
        self.source.currentIndexChanged.connect(self._source_changed)
        choose = QPushButton("Choose image…")
        choose.setToolTip(f"Choose a picture for the {title}.")
        choose.clicked.connect(lambda: self.on_change(True))
        clear = QPushButton("Remove image")
        clear.clicked.connect(lambda: self.on_change(False))
        self.pattern = combo([("solid", "Solid color"), ("diagonal", "Diagonal stripes"),
                              ("striped", "Horizontal stripes"), ("dots", "Dots"),
                              ("grid", "Grid"), ("squares", "Squares"),
                              ("rugged", "Rugged texture"),
                              ("bauhaus", "Bauhaus geometry"), ("swiss_grid", "Swiss grid"),
                              ("tessellation", "Tessellation / mosaic"), ("chevron", "Chevron / herringbone"),
                              ("guilloche", "Guilloché linework"), ("millefleur", "Millefleur"),
                              ("chinoiserie", "Chinoiserie / Toile de Jouy"),
                              ("foliage", "Foliage / herbarium"), ("arts_crafts", "Arts and Crafts"),
                              ("marbled", "Marbled paper"), ("damask", "Damask / brocade"),
                              ("art_nouveau", "Art Nouveau"), ("art_deco", "Art Deco"),
                              ("paisley", "Paisley / filigree")])
        self.pattern.currentIndexChanged.connect(lambda _: self.show_image(self.image_path))
        for box in (self.pattern, self.source):          # long entries must not widen the screen
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(14)
        self.color_button = QPushButton("Choose…")
        self.color_button.clicked.connect(self.choose_color)

        generated = QWidget()
        gen_form = QFormLayout(generated)
        gen_form.setContentsMargins(0, 0, 0, 0)
        gen_form.addRow("Pattern", self.pattern)
        gen_form.addRow("Background colour", self.color_button)

        image_controls = QWidget()
        img_layout = QVBoxLayout(image_controls)
        img_layout.setContentsMargins(0, 0, 0, 0)
        img_layout.addWidget(choose)
        img_layout.addWidget(clear)
        img_layout.addStretch()

        self.controls = QStackedWidget()
        self.controls.addWidget(generated)
        self.controls.addWidget(image_controls)
        self.controls.currentChanged.connect(self._fit_controls)

        preview_col = QVBoxLayout()
        preview_col.setContentsMargins(0, 0, 0, 0)
        preview_col.addWidget(self.preview)
        preview_col.addWidget(self.caption)

        buttons = QVBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.addWidget(self.source)
        buttons.addWidget(self.controls)
        buttons.addStretch()

        row = QHBoxLayout(self)
        row.addLayout(preview_col)
        row.addLayout(buttons, 1)
        self._fit_controls()

    def _fit_controls(self, current: int = -1) -> None:
        """Only the page in view counts for the width (hidden choices must not widen the screen)."""
        from PySide6.QtWidgets import QSizePolicy

        current = self.controls.currentIndex() if current < 0 else current
        for index in range(self.controls.count()):
            policy = QSizePolicy.Policy.Preferred if index == current else QSizePolicy.Policy.Ignored
            self.controls.widget(index).setSizePolicy(policy, policy)
        self.controls.adjustSize()

    def set_legacy(self, legacy: bool) -> None:
        """The pattern and colour choices belong to the older (pre-0.10) cover; current designs use a picture."""
        self.legacy = legacy
        self.source.setVisible(legacy)
        if not legacy:
            self.controls.setCurrentIndex(1)
        else:
            self.controls.setCurrentIndex(0 if self.source.currentData() == "generated" else 1)
        self.show_image(self.image_path)

    def _source_changed(self, _):
        self.controls.setCurrentIndex(0 if self.source.currentData() == "generated" else 1)
        if self.source.currentData() == "generated" and self.image_path:
            self.on_change(False)
        elif self.source.currentData() == "image" and not self.image_path:
            self.on_change(True)

    def choose_color(self):
        color = QColorDialog.getColor(parent=self)
        if color.isValid():
            self.background = color.name()
            self.show_image(self.image_path)

    def set_design(self, path: Path | None, background: str, pattern: str):
        self.image_path = path
        self.background = background or "#17324d"
        self.pattern.blockSignals(True)
        set_combo(self.pattern, pattern)
        self.pattern.blockSignals(False)
        self.source.blockSignals(True)
        self.source.setCurrentIndex(1 if path else 0)
        self.source.blockSignals(False)
        self.controls.setCurrentIndex(0 if self.source.currentData() == "generated" else 1)
        self.show_image(path)

    def show_image(self, path: Path | None) -> None:
        self.image_path = path
        if path is not None and path.is_file():
            self.preview.setPixmap(QPixmap(str(path)).scaled(self.preview.width() - 4, self.preview.height() - 4,
                                                             Qt.AspectRatioMode.KeepAspectRatio,
                                                             Qt.TransformationMode.SmoothTransformation))
            self.caption.setText("Image")
        elif not getattr(self, "legacy", True):
            self.preview.clear()
            self.preview.setText("No picture: the cover design (Design screen) is used.")
            self.caption.setText("")
        else:
            pattern = self.pattern.currentData()
            label = PATTERN_LABELS.get(pattern, "Solid color")
            art = QPixmap(self.preview.width(), self.preview.height())
            art.fill(QColor(self.background))
            painter = QPainter(art)
            _paint_cover_pattern(painter, self.preview.width(), self.preview.height(), pattern)
            painter.end()
            self.preview.setPixmap(art)
            self.caption.setText(label)


class CoverPrintScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state

        cover = QGroupBox("Cover")
        cover_layout = QVBoxLayout(cover)
        self.front = ImagePicker("front cover", lambda pick: self.pick_image("front_image", pick))
        self.back = ImagePicker("back cover", lambda pick: self.pick_image("back_image", pick))
        self.wrap_preview = QLabel("")
        self.wrap_preview.setMinimumHeight(150)
        self.wrap_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.wrap_preview.setStyleSheet("border: 1px solid #dce4ef; background: #ffffff;")
        self.live_cover_preview = QLabel()
        self.live_cover_preview.setFixedSize(260, 360)
        self.live_cover_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.live_cover_preview.setStyleSheet("border: 1px solid #94a3b8; background: #ffffff;")
        self.logo_position = combo([("top_left", "Top left"), ("top_right", "Top right"),
                                    ("middle", "Middle"), ("watermark", "Watermark")])
        self.journal_name_single_line = QCheckBox("Keep journal name on one line")
        self.issue_details_one_line = QCheckBox("Combine volume, issue, month and year on one line")
        self.detail_positions = {}
        self.logo_label = QLabel("No logo selected")
        self.logo_button = QPushButton("Use journal logo")
        self.logo_button.clicked.connect(self.pick_logo)
        self.remove_logo_button = QPushButton("Remove")
        self.remove_logo_button.clicked.connect(self.remove_logo)
        logo_row = QHBoxLayout()
        logo_row.addWidget(self.logo_button)
        logo_row.addWidget(self.remove_logo_button)
        logo_row.addWidget(self.logo_label, 1)
        self.cover_intro = note("")
        cover_layout.addWidget(self.cover_intro)
        pickers = QHBoxLayout()
        pickers.addWidget(self.front)
        pickers.addWidget(self.back)
        cover_layout.addLayout(pickers)
        # The picture below is made by the real export code (the same as the Design screen preview).
        self.live_cover_preview.setVisible(False)
        cover_layout.addWidget(note("The cover below is made by the export itself, so it is exactly what will "
                                    "print; it follows saved changes after a moment."))
        cover_layout.addWidget(self.wrap_preview)
        # Settings of the older (pre-0.10) cover only; hidden for the current cover designs.
        self.legacy_group = QGroupBox("Older cover design (journals made before version 0.10)")
        legacy_layout = QVBoxLayout(self.legacy_group)
        cover_form = QFormLayout()
        cover_form.addRow("Cover logo", logo_row)
        cover_form.addRow("Logo placement", self.logo_position)
        cover_form.addRow(self.journal_name_single_line)
        cover_form.addRow(self.issue_details_one_line)
        legacy_layout.addLayout(cover_form)

        detail_group = QGroupBox("Choose where each cover detail appears")
        detail_grid = QGridLayout(detail_group)
        detail_fields = [
            ("journal_name", "Journal name"), ("issue_name", "Issue name"),
            ("volume", "Volume"), ("issue_number", "Issue number"),
            ("month", "Month"), ("year", "Year"), ("publisher", "Publisher"),
            ("website", "Website"), ("email", "Email"), ("print_issn", "Print ISSN"),
            ("online_issn", "Online ISSN"),
        ]
        for index, (key, label) in enumerate(detail_fields):
            row, pair = divmod(index, 2)
            column = pair * 2
            choice = combo([("top", "Top"), ("bottom", "Bottom"), ("hide", "Hide")])
            choice.currentIndexChanged.connect(self.update_live_preview)
            self.detail_positions[key] = choice
            detail_grid.addWidget(QLabel(label), row, column)
            detail_grid.addWidget(choice, row, column + 1)
        legacy_layout.addWidget(detail_group)
        cover_layout.addWidget(self.legacy_group)

        printing = QGroupBox("Printing")
        form = QFormLayout(printing)
        self.binding = combo([(STAPLE, "Staples (saddle stitch): booklet order, pages in fours"),
                              (GLUE, "Glue binding (professional): page order, cover with spine")])
        self.gutter_staple = spin(5, 0, 30, 0.5, 1, " mm", click_only=True)
        self.gutter_glue = spin(12, 0, 30, 0.5, 1, " mm", click_only=True)
        self.crop_marks = QCheckBox("Print crop and fold marks on covers")
        self.paper_profiles = {}
        self.thickness = spin(0.1, 0.03, 0.5, 0.005, 3, " mm", click_only=True)
        self.glue = spin(0.5, 0, 5, 0.1, 2, " mm", click_only=True)
        self.bleed = spin(3, 0, 10, 0.5, 1, " mm", click_only=True)
        self.stack = spin(0, 0, 100, 0.1, 2, " mm", click_only=True)
        self.edge = spin(5, 0, 20, 0.5, 1, " mm", click_only=True)
        self.min_spine = spin(5, 0, 30, 0.5, 1, " mm", click_only=True)
        self.staple_warning = int_spin(60, 8, 400, click_only=True)
        form.addRow("Binding", self.binding)
        form.addRow("Binding gutter, staples (each page moves half of it outwards)", self.gutter_staple)
        form.addRow("Binding gutter, glue (each page moves half of it outwards)", self.gutter_glue)
        form.addRow(self.crop_marks)
        form.addRow(note("Paper profiles control the printer instructions and whether to convert interiors to grayscale."))
        for paper in ("A5", "A4", "A3", "A2", "other"):
            duplex = QCheckBox("Duplex")
            flip = combo([("auto", "Flip: automatic"), ("short", "Flip short edge"), ("long", "Flip long edge")])
            flip.setToolTip("Automatic is right for most printers: long edge for pages in reading order (glue), "
                            "short edge for folded booklets (staples). Change it only if the calibration sheet "
                            "comes out upside down on the back.")
            colour = combo([("grayscale", "Black and white"), ("color", "Colour")])
            row = QHBoxLayout()
            row.addWidget(duplex)
            row.addWidget(flip)
            row.addWidget(colour)
            self.paper_profiles[paper] = (duplex, flip, colour)
            form.addRow("Other sizes (B5, 6 × 9 in …)" if paper == "other" else f"{paper} paper profile", row)
        from ...cover.spine import COVER_GSM_CHOICES, GSM_CHOICES, PAPER_TYPES

        self.paper_gsm = QComboBox()
        self.paper_gsm.setEditable(True)
        self.paper_gsm.addItems([str(g) for g in GSM_CHOICES])
        self.paper_type = combo([(key, label) for key, (label, _f) in PAPER_TYPES.items()])
        self.cover_gsm = QComboBox()
        self.cover_gsm.setEditable(True)
        self.cover_gsm.addItems([str(g) for g in COVER_GSM_CHOICES])
        gsm_row = QHBoxLayout()
        gsm_row.addWidget(self.paper_gsm)
        gsm_row.addWidget(QLabel("GSM"))
        gsm_row.addWidget(self.paper_type, 1)
        form.addRow("Inside pages: paper", gsm_row)
        cover_row = QHBoxLayout()
        cover_row.addWidget(self.cover_gsm)
        cover_row.addWidget(QLabel("GSM"))
        cover_row.addStretch()
        form.addRow("Cover card", cover_row)
        from ...cover.wrap import COVER_SHEET_CHOICES

        self.cover_sheet = combo(list(COVER_SHEET_CHOICES.items()))
        self.cover_sheet.setToolTip("The sheet the complete cover (back, spine, front) is printed on. "
                                    "Glue binding only: stapled covers use A4 for A5 issues, A3 for A4.")
        form.addRow("Complete cover printed on", self.cover_sheet)
        self.binding.currentIndexChanged.connect(
            lambda _i: self.cover_sheet.setEnabled(self.binding.currentData() == GLUE))
        self.thickness.setReadOnly(True)
        self.thickness.setToolTip("Worked out from the paper's GSM and kind.")
        form.addRow("One sheet is about", self.thickness)
        form.addRow("Measured thickness of a printed copy (0 = not measured; replaces the calculation)",
                    self.stack)
        for box in (self.paper_gsm, self.cover_gsm):
            box.currentTextChanged.connect(self._paper_changed)
        self.paper_type.currentIndexChanged.connect(self._paper_changed)
        form.addRow("Glue allowance", self.glue)
        form.addRow("Bleed (glue cover)", self.bleed)
        form.addRow("Printer's unprintable edge", self.edge)
        form.addRow("Smallest spine for spine text", self.min_spine)
        form.addRow("Warn when a stapled issue has more pages than", self.staple_warning)
        self.restore_print_button = QPushButton("Restore print defaults")
        self.restore_print_button.setToolTip("Restore default binding, margins, paper profiles and cover measurements.")
        self.restore_print_button.clicked.connect(self.restore_print_defaults)
        form.addRow(self.restore_print_button)

        spine = QGroupBox("Spine calculator")
        spine_form = QFormLayout(spine)
        self.pages = int_spin(80, 4, 2000, click_only=True)
        self.pages.setProperty("untracked", True)     # a calculator entry, not a setting
        self.pages.valueChanged.connect(self.calculate)
        self.result = QLabel()
        self.result.setWordWrap(True)
        spine_form.addRow("Interior pages", self.pages)
        spine_form.addRow(self.result)
        for box in (self.thickness, self.glue, self.bleed, self.stack, self.min_spine):
            box.valueChanged.connect(self.calculate)

        save = QPushButton("Save cover and print settings")
        save.setDefault(True)
        save.clicked.connect(self.save)
        inner = QWidget()
        inner_layout = QVBoxLayout(inner)
        for box in (cover, printing, spine):
            inner_layout.addWidget(box)
        inner_layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        bottom = QHBoxLayout()
        bottom.addStretch()
        bottom.addWidget(save)
        layout = QVBoxLayout(self)
        layout.addWidget(scroll)
        layout.addLayout(bottom)
        state.issue_changed.connect(self.load)
        state.journal_changed.connect(self.load)
        state.data_changed.connect(self.update_live_preview)
        self.front.pattern.currentIndexChanged.connect(self.update_live_preview)
        self.back.pattern.currentIndexChanged.connect(self.update_live_preview)
        self.front.color_button.clicked.connect(self.update_live_preview)
        self.logo_position.currentIndexChanged.connect(self.update_live_preview)
        self.journal_name_single_line.toggled.connect(self.update_live_preview)
        self.issue_details_one_line.toggled.connect(self.update_live_preview)

    def showEvent(self, event) -> None:
        """Always show the latest saved values (another screen may have changed them)."""
        super().showEvent(event)
        from ..common import has_unsaved

        if not has_unsaved(self):
            self.load()

    def load(self) -> None:
        issue = self.state.issue
        self.setEnabled(issue is not None)
        if issue is None:
            return
        s = issue.load()
        journal = self.state.journal.load_journal() if self.state.journal else None
        self._theme_front_color, self._theme_back_color = (
            cover_colors(journal, s.cover) if journal else (s.cover.front_background, s.cover.back_background))
        self.front.set_design(issue.assets / s.cover.front_image if s.cover.front_image else None,
                              s.cover.front_background, s.cover.front_pattern)
        self.back.set_design(issue.assets / s.cover.back_image if s.cover.back_image else None,
                             s.cover.back_background, s.cover.back_pattern)
        legacy = (getattr(journal, "cover_style", "legacy") if journal else "legacy") == "legacy"
        self.legacy_group.setVisible(legacy)
        self.front.set_legacy(legacy)
        self.back.set_legacy(legacy)
        self.cover_intro.setText(
            "Choose an image or create each cover in software with a solid colour or pattern. Journal and issue "
            "details are printed over both." if legacy else
            "Optional pictures for the front and back cover. The cover design, colours, logo and spine are set "
            "on the Design screen, where the finished cover is shown exactly as it will print.")
        self.logo_label.setText(s.cover.logo_image or "No logo selected")
        set_combo(self.logo_position, s.cover.logo_position)
        self.journal_name_single_line.setChecked(s.cover.journal_name_single_line)
        self.issue_details_one_line.setChecked(s.cover.issue_details_one_line)
        for key, choice in self.detail_positions.items():
            set_combo(choice, s.cover.detail_positions.get(key, "hide"))
        self.update_live_preview()
        p = s.printing
        set_combo(self.binding, p.binding_mode)
        set_combo(self.cover_sheet, getattr(s.export, "cover_sheet", "auto") or "auto")
        self.cover_sheet.setEnabled(p.binding_mode == GLUE)
        self.gutter_staple.setValue(p.gutter_staple_mm)
        self.gutter_glue.setValue(p.gutter_glue_mm)
        self.crop_marks.setChecked(p.crop_marks)
        for paper, controls in self.paper_profiles.items():
            profile = p.paper_profiles.get(paper, {})
            duplex, flip, colour = controls
            duplex.setChecked(profile.get("duplex", True))
            set_combo(flip, profile.get("flip_edge", "auto") if p.flip_choice else "auto")
            set_combo(colour, profile.get("color_mode", "grayscale" if p.grayscale else "color"))
        self.thickness.setValue(p.paper_thickness_mm)
        self.paper_gsm.setCurrentText(f"{p.paper_gsm:g}")
        set_combo(self.paper_type, p.paper_type)
        self.cover_gsm.setCurrentText(f"{p.cover_gsm:g}")
        self._paper_changed()
        self.glue.setValue(p.glue_allowance_mm)
        self.bleed.setValue(p.bleed_mm)
        self.stack.setValue(p.measured_stack_mm)
        self.edge.setValue(p.unprintable_edge_mm)
        self.min_spine.setValue(p.min_spine_for_text_mm)
        self.staple_warning.setValue(p.stapled_page_warning)
        total = sum(a.page_count for a in issue.load_articles(s)) + 8
        self.pages.setValue(max(4, total + total % 2))
        self.calculate()
        mark_clean(self)

    def collect(self):
        s = self.state.issue.load()
        s.cover.logo_position = self.logo_position.currentData()
        s.cover.journal_name_single_line = self.journal_name_single_line.isChecked()
        s.cover.issue_details_one_line = self.issue_details_one_line.isChecked()
        s.cover.detail_positions = {key: choice.currentData() for key, choice in self.detail_positions.items()}
        s.cover.front_background = self.front.background
        s.cover.back_background = self.back.background
        s.cover.front_pattern = self.front.pattern.currentData()
        s.cover.back_pattern = self.back.pattern.currentData()
        p = s.printing
        p.binding_mode = self.binding.currentData()
        s.export.cover_sheet = self.cover_sheet.currentData() or "auto"
        p.gutter_staple_mm = self.gutter_staple.value()
        p.gutter_glue_mm = self.gutter_glue.value()
        p.crop_marks = self.crop_marks.isChecked()
        p.paper_profiles = {
            paper: {"duplex": duplex.isChecked(), "flip_edge": flip.currentData(),
                    "color_mode": colour.currentData()}
            for paper, (duplex, flip, colour) in self.paper_profiles.items()
        }
        p.flip_choice = True             # from here on the saved edges are the person's own (or automatic)
        p.paper_gsm = self._number(self.paper_gsm, p.paper_gsm)
        p.paper_type = self.paper_type.currentData() or "ordinary"
        p.cover_gsm = self._number(self.cover_gsm, p.cover_gsm)
        from ...cover.spine import paper_caliper_mm

        p.paper_thickness_mm = paper_caliper_mm(p.paper_gsm, p.paper_type) or self.thickness.value()
        p.glue_allowance_mm = self.glue.value()
        p.bleed_mm = self.bleed.value()
        p.measured_stack_mm = self.stack.value()
        p.unprintable_edge_mm = self.edge.value()
        p.min_spine_for_text_mm = self.min_spine.value()
        p.stapled_page_warning = self.staple_warning.value()
        return s

    def restore_print_defaults(self) -> None:
        defaults = PrintSettings()
        set_combo(self.binding, defaults.binding_mode)
        self.gutter_staple.setValue(defaults.gutter_staple_mm)
        self.gutter_glue.setValue(defaults.gutter_glue_mm)
        self.crop_marks.setChecked(defaults.crop_marks)
        self.thickness.setValue(defaults.paper_thickness_mm)
        self.glue.setValue(defaults.glue_allowance_mm)
        self.bleed.setValue(defaults.bleed_mm)
        self.stack.setValue(defaults.measured_stack_mm)
        self.edge.setValue(defaults.unprintable_edge_mm)
        self.min_spine.setValue(defaults.min_spine_for_text_mm)
        self.staple_warning.setValue(defaults.stapled_page_warning)
        for paper, (duplex, flip, colour) in self.paper_profiles.items():
            duplex.setChecked(True)
            set_combo(flip, "auto")
            set_combo(colour, "grayscale" if defaults.grayscale else "color")
        self.calculate()
        self.state.message.emit("Print defaults restored; save the settings to keep them")

    def save(self) -> None:
        if self.state.issue is None:
            return
        self.state.issue.save(self.collect())
        self.state.data_changed.emit()
        self.state.message.emit("Cover and print settings saved")
        info(self, "Saved", "Cover and print settings saved.")
        mark_clean(self)

    @staticmethod
    def _number(box, fallback: float) -> float:
        try:
            value = float(box.currentText().strip().replace(",", "."))
            return value if 20 <= value <= 600 else fallback
        except ValueError:
            return fallback

    def _paper_changed(self, *_args) -> None:
        from ...cover.spine import paper_caliper_mm

        self.thickness.setValue(paper_caliper_mm(self._number(self.paper_gsm, 80),
                                                 self.paper_type.currentData() or "ordinary"))
        self.calculate()

    def calculate(self) -> None:
        if self.state.issue is None:
            return
        from ...cover.wrap import COVER_SHEETS, cover_sheet, journal_thickness

        s = self.collect()
        wrap = wrap_size(s.layout.page_size, self.pages.value(), physical(s),
                         measured_stack_mm=s.printing.measured_stack_mm or None)
        figures = journal_thickness(s, self.pages.value())
        text = (f"{figures['sheets']} sheets of about {figures['sheet_mm']:g} mm: the journal is about "
                f"{figures['block_mm']:g} mm thick. ")
        if s.printing.binding_mode != GLUE:
            text += ("Stapled: the cover (back and front) is printed on one sheet twice the page size, "
                     "folded with the pages; there is no spine.")
            self.result.setText(text)
            self._update_wrap_preview(wrap, s.printing.binding_mode)
            return
        text += (f"Spine {wrap.spine_mm:g} mm (with the cover card and glue). "
                 f"Complete cover {wrap.width_mm:g} × {wrap.height_mm:g} mm (with {wrap.bleed_mm:g} mm bleed). ")
        sheet = cover_sheet(wrap, s)
        if sheet is None:
            text += "It does not fit the sheet chosen above: separate cover pages will be made."
        else:
            text += f"Printed on {sheet[0]}" + (f" ({sheet[1]:g} × {sheet[2]:g} mm)." if sheet[0] not in COVER_SHEETS
                                                  else ".")
        if not wrap.spine_text_allowed:
            text += " Spine too thin for text: it will be left blank."
        self.result.setText(text)
        self._update_wrap_preview(wrap, s.printing.binding_mode)

    def _real_cover_preview(self, wrap, binding_mode: str) -> bool:
        """Show the cover exactly as the export makes it (current designs). False for the older design."""
        issue_folder, journal_folder = self.state.issue, self.state.journal
        if issue_folder is None or journal_folder is None:
            return False
        from ...cover.styles import STYLES

        if getattr(journal_folder.load_journal(), "cover_style", "legacy") not in STYLES:
            return False
        name = "spread" if binding_mode == GLUE else "front_cover"
        caption = (f"Back  |  spine {wrap.spine_mm:g} mm  |  front" if binding_mode == GLUE else "Front cover")
        picture = issue_folder.work / "_preview" / "cache" / f"{name}.png"

        def show(path: Path, note_text: str) -> None:
            pixmap = QPixmap(str(path))
            if pixmap.isNull():
                return
            self.wrap_preview.setPixmap(pixmap.scaled(540, 300, Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
            self.wrap_preview.setToolTip(f"{caption}. {note_text}")

        if picture.is_file():
            show(picture, "Updating…")
        else:
            self.wrap_preview.setPixmap(QPixmap())
            self.wrap_preview.setText("Making the cover picture…")
        worker = getattr(self, "_cover_worker", None)
        if worker is not None and worker.isRunning():
            self._cover_again = True
            return True
        from ...preview import build_preview
        from ..common import Worker

        self._cover_again = False
        work = issue_folder.work / "_preview"
        self._cover_worker = Worker(lambda progress: build_preview(journal_folder, issue_folder, work, progress),
                                    self)

        def done(_images) -> None:
            if picture.is_file():
                show(picture, "As it will be exported.")
                self.wrap_preview.setText("")
            if getattr(self, "_cover_again", False):
                self._cover_again = False
                self.calculate()

        self._cover_worker.finished_ok.connect(done)
        self._cover_worker.failed.connect(lambda text: self.wrap_preview.setText(
            "The cover picture could not be made: " + text.strip().splitlines()[-1][:200]))
        self._cover_worker.start()
        return True

    def _update_wrap_preview(self, wrap, binding_mode: str) -> None:
        try:
            if self._real_cover_preview(wrap, binding_mode):
                return
        except Exception:
            pass
        if binding_mode != GLUE:
            self.wrap_preview.setPixmap(QPixmap())
            self.wrap_preview.setText("Glue binding wrap preview appears here.")
            return
        width, height = 540, 140
        pixmap = QPixmap(width, height)
        pixmap.fill(QColor("#ffffff"))
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        margin = 10
        usable = width - 2 * margin
        spine_px = max(14, min(int(usable * 0.15), int(wrap.spine_mm * 2)))
        side_px = (usable - spine_px) // 2
        back_rect = (margin, margin, side_px, height - 2 * margin)
        spine_rect = (margin + side_px, margin, spine_px, height - 2 * margin)
        front_rect = (margin + side_px + spine_px, margin, side_px, height - 2 * margin)
        painter.fillRect(*back_rect, QColor(getattr(self, "_theme_back_color", self.back.background)))
        painter.fillRect(*spine_rect, QColor("#e2e8f0"))
        painter.fillRect(*front_rect, QColor(getattr(self, "_theme_front_color", self.front.background)))
        painter.setPen(QPen(QColor("#94a3b8"), 1))
        painter.drawRect(*back_rect)
        painter.drawRect(*spine_rect)
        painter.drawRect(*front_rect)
        painter.setPen(QPen(QColor("#0f172a"), 1))
        painter.drawText(margin + 8, height - 18, f"Back   |   Spine {wrap.spine_mm:g} mm   |   Front")
        painter.end()
        self.wrap_preview.setPixmap(pixmap)
        self.wrap_preview.setText("")

    def pick_image(self, field: str, pick: bool) -> None:
        issue = self.state.issue
        if issue is None:
            return
        s = self.collect()
        if pick:
            file, _ = QFileDialog.getOpenFileName(self, "Choose cover picture", "", "Images (*.png *.jpg *.jpeg)")
            if not file:
                picker = self.front if field == "front_image" else self.back
                picker.source.blockSignals(True)
                picker.source.setCurrentIndex(0 if not picker.image_path else 1)
                picker.source.blockSignals(False)
                return
            issue.assets.mkdir(parents=True, exist_ok=True)
            name = ("front" if field == "front_image" else "back") + Path(file).suffix.lower()
            shutil.copyfile(file, issue.assets / name)
            setattr(s.cover, field, name)
        else:
            setattr(s.cover, field, "")
        issue.save(s)
        self.load()

    def pick_logo(self) -> None:
        issue = self.state.issue
        journal_folder = self.state.journal
        if issue is None or journal_folder is None:
            return
        journal = journal_folder.load_journal()
        source = journal_folder.logo_path(journal)
        if source is None:
            info(self, "Journal logo", "Add the journal logo on the Journal screen first.")
            return
        s = self.collect()
        issue.assets.mkdir(parents=True, exist_ok=True)
        name = "cover_logo" + source.suffix.lower()
        shutil.copyfile(source, issue.assets / name)
        s.cover.logo_image = name
        issue.save(s)
        self.load()

    def update_live_preview(self, *_args) -> None:
        issue_folder = self.state.issue
        journal_folder = self.state.journal
        if issue_folder is None or journal_folder is None:
            self.live_cover_preview.clear()
            return
        settings = issue_folder.load()
        journal = journal_folder.load_journal()
        front_color, _back_color = cover_colors(journal, settings.cover)
        width, height = self.live_cover_preview.width(), self.live_cover_preview.height()
        page = QPixmap(width, height)
        page.fill(QColor(front_color))
        painter = QPainter(page)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        cover_image = issue_folder.assets / settings.cover.front_image if settings.cover.front_image else None
        if cover_image is not None and cover_image.is_file():
            image = QPixmap(str(cover_image)).scaled(width, height, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                      Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap((width - image.width()) // 2, (height - image.height()) // 2, image)
        else:
            self._paint_preview_pattern(painter, width, height, self.front.pattern.currentData())
        painter.fillRect(0, int(height * .14), width, int(height * .76), QColor(0, 0, 0, 135))
        _primary, accent, _pale = palette(journal)
        painter.fillRect(0, height - max(3, int(height * .01)), width,
                         max(3, int(height * .01)), QColor(accent))

        logo_path = issue_folder.assets / settings.cover.logo_image if settings.cover.logo_image else None
        if logo_path is not None and logo_path.is_file():
            logo = QPixmap(str(logo_path))
            position = self.logo_position.currentData()
            fraction = .42 if position == "watermark" else .16 if position in ("top_left", "top_right") else .24
            max_width = int(width * fraction)
            max_height = int(height * (.42 if position == "watermark" else TOP_LOGO_MAX_HEIGHT
                                       if position in ("top_left", "top_right") else .16))
            scaled = logo.scaled(max_width, max_height, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
            if position in ("middle", "watermark"):
                x, y = (width - scaled.width()) // 2, (height - scaled.height()) // 2
            elif position == "top_left":
                x, y = int(width * .06), int(height * TOP_LOGO_TOP_INSET)
            else:
                x, y = width - scaled.width() - int(width * .06), int(height * TOP_LOGO_TOP_INSET)
            painter.save()
            if position == "watermark":
                painter.setOpacity(.2)
            painter.drawPixmap(x, y, scaled)
            painter.restore()

        details = {
            "journal_name": journal.title,
            "issue_name": settings.title.strip(),
            "tagline": journal.cover_tagline,
            "volume": f"Volume {settings.volume}",
            "issue_number": f"Issue {settings.number}",
            "month": settings.month,
            "year": str(settings.year),
            "publisher": journal.publisher,
            "website": journal.website,
            "email": journal.email,
            "print_issn": f"Print ISSN {journal.print_issn}" if journal.print_issn else "",
            "online_issn": f"Online ISSN {journal.e_issn}" if journal.e_issn else "",
        }
        positions = {key: combo.currentData() for key, combo in self.detail_positions.items()}
        x_margin = int(width * .08)
        logo_position = self.logo_position.currentData()
        painter.setPen(QColor("white"))
        for position, y_fraction in (("top", .06), ("bottom", .68)):
            keys = [key for key, value in details.items()
                    if value and positions.get(key, "top" if key == "tagline" else "hide") == position]
            rows = []
            issue_keys = [key for key in ("volume", "issue_number", "month", "year") if key in keys]
            if self.issue_details_one_line.isChecked() and issue_keys:
                metadata_parts = []
                has_month_and_year = "month" in issue_keys and "year" in issue_keys
                for key in issue_keys:
                    if key == "year" and has_month_and_year:
                        continue
                    if key == "month" and has_month_and_year:
                        metadata_parts.append(f"{details['month']} {details['year']}")
                    elif key == "volume":
                        metadata_parts.append(f"Volume {settings.volume}")
                    elif key == "issue_number":
                        metadata_parts.append(f"Issue {settings.number}")
                    else:
                        metadata_parts.append(details[key])
                metadata = " • ".join(metadata_parts)
                first_meta = min(keys.index(key) for key in issue_keys)
                rows.extend((key, details[key]) for key in keys[:first_meta])
                rows.append(("issue_metadata", metadata))
                rows.extend((key, details[key]) for key in keys[first_meta:] if key not in issue_keys)
            else:
                if "month" in keys and "year" in keys:
                    rows.append(("month_year", f"{details['month']} {details['year']}"))
                    keys.remove("month")
                    keys.remove("year")
                rows.extend((key, details[key]) for key in keys)
            y = int(height * y_fraction)
            left = x_margin
            right = width - x_margin
            if position == "top" and logo_path is not None and logo_position == "top_right":
                right = int(width * .70)
            elif position == "top" and logo_path is not None and logo_position == "top_left":
                left = int(width * .30)
            for key, text in rows:
                font = painter.font()
                font.setBold(key == "journal_name")
                font.setItalic(key == "issue_name")
                point_size = 13 if key == "journal_name" else 10 if key == "issue_name" else 8
                if ((key == "journal_name" and self.journal_name_single_line.isChecked())
                        or key == "issue_metadata"):
                    minimum_size = 7 if key == "journal_name" else 6
                    while point_size > minimum_size:
                        font.setPointSize(point_size)
                        if QFontMetrics(font).horizontalAdvance(text) <= right - left:
                            break
                        point_size -= 1
                font.setPointSize(point_size)
                painter.setFont(font)
                flags = Qt.AlignmentFlag.AlignLeft
                if key in ("journal_name", "issue_metadata"):
                    flags |= Qt.TextFlag.TextSingleLine
                painter.drawText(QRect(left, y, right - left, 22), int(flags), text)
                y += 23
        painter.end()
        self.live_cover_preview.setPixmap(page)

    def _paint_preview_pattern(self, painter: QPainter, width: int, height: int, pattern: str) -> None:
        _paint_cover_pattern(painter, width, height, pattern)

    def remove_logo(self) -> None:
        issue = self.state.issue
        if issue is None:
            return
        s = self.collect()
        s.cover.logo_image = ""
        issue.save(s)
        self.load()
