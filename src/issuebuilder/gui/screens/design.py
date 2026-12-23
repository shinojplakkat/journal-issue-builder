"""Design screen: choose a style set, adjust it, and see the real pages.

The preview is made by the same code as the export, so what is shown here is
what the PDF will look like.
"""

from __future__ import annotations


from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QColorDialog, QDoubleSpinBox, QFormLayout, QFrame,
                               QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QToolButton, QVBoxLayout, QWidget)

from ...builder.word_layout import AUTHOR_PLACEMENTS, FIRST_PAGE_DESIGNS, TABLE_STYLES
from ...cover.wrap import SPINE_STYLE_NAMES, spine_default_background
from ...builder.front_matter import CONTENTS_STYLES
from ...cover.styles import BACK_DESIGNS, BACK_LOGO_POSITIONS, COVER_PARTS, STYLE_NAMES
from ...logo import COLOURS as LOGO_COLOURS, PLACES as LOGO_PLACES
from ...pdfops.stamp import LOGO_POSITIONS
from ...preview import PAGES, build_preview
from ...references import STYLES
from ...settings.defaults import PAGE_SIZE_CHOICES
from ...settings.templates import TEMPLATES, apply_template, sample_cover_art
from ..common import AppState, Worker, combo, error, note, set_combo
from .layout import font_box


def heading_label(text: str) -> QLabel:
    label = QLabel(f"<b>{text}</b>")
    label.setWordWrap(True)
    return label


def spine_sketch(screen, width_px: int = 380) -> tuple[QPixmap, str]:
    """The spine drawn from the screen's current choices, lying on its side, and a line about it."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QFont, QFontMetrics, QPainter, QTransform

    from ...cover.spine import wrap_size
    from ...cover.wrap import physical, spine_colours, spine_margins, spine_shapes, spine_text
    from ...settings.defaults import PAPER_SIZES_MM

    journal_folder, issue_folder = screen.state.journal, screen.state.issue
    if journal_folder is None or issue_folder is None:
        return QPixmap(), "Open an issue to see its spine."
    journal = journal_folder.load_journal()
    issue = issue_folder.load()
    journal.spine_style = screen.spine_style.currentData() or "match"
    journal.cover_style = screen.cover_style.currentData() or journal.cover_style
    journal.spine_title = screen.spine_title.currentData() or "full"
    journal.spine_show_volume = screen.spine_volume.isChecked()
    journal.spine_show_year = screen.spine_year.isChecked()
    journal.spine_show_logo = screen.spine_logo.isChecked()
    journal.spine_background = (screen.spine_background.property("colour") or "") \
        if screen.spine_background.property("own") else ""
    journal.spine_text_color = screen.spine_text_colour.property("colour") or "#FFFFFF"
    issue.cover.spine_text = screen.spine_own_text.text().strip()
    page_size = screen.page_size.currentData() or issue.layout.page_size
    length_mm = PAPER_SIZES_MM[page_size][1]
    counted = sum(int(getattr(a, "page_count", 0) or 0) for a in issue_folder.load_articles(issue))
    pages = counted + 8 if counted else 96
    size = wrap_size(page_size, pages, physical(issue), trimmed=True)
    thickness_mm = max(size.spine_mm, 2.0)
    background, colour = spine_colours(journal)
    text = spine_text(journal, issue) if size.spine_text_allowed else ""

    scale = width_px / length_mm                       # pixels per mm along the spine
    across = max(thickness_mm * scale, 30.0)           # widened across so the words can be read
    zoom = across / (thickness_mm * scale)
    pixmap = QPixmap(width_px + 2, int(across) + 2)
    pixmap.fill(QColor("#FFFFFF"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.fillRect(QRectF(1, 1, width_px, across), QColor(background))
    for fill, x, y, w, h in spine_shapes(journal, thickness_mm, length_mm):
        # Standing spine (x across, y down from the head) turned a quarter to the left.
        painter.fillRect(QRectF(1 + y * scale, 1 + across - (x + w) * scale * zoom, h * scale, w * scale * zoom),
                         QColor(fill))
    head_mm, foot_mm = spine_margins(journal, length_mm)
    logo_room = 0.0
    logo_path = journal_folder.logo_path(journal)
    if journal.spine_show_logo and logo_path is not None:
        logo_mm = min(thickness_mm * 0.8, 12)
        logo_room = logo_mm + 4
        logo = QPixmap(str(logo_path)).transformed(QTransform().rotate(-90))
        side = max(8, int(min(logo_mm * scale * zoom, across * 0.8)))
        logo = logo.scaled(side, side, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        painter.drawPixmap(int(1 + head_mm * scale), int(1 + (across - logo.height()) / 2), logo)
    if text:
        start = (head_mm + logo_room) * scale
        room = max(10.0, (length_mm - head_mm - foot_mm - logo_room) * scale)
        font = QFont(journal.cover_title_font or "Liberation Sans")
        font.setBold(True)
        font.setPixelSize(max(7, int(min(across * 0.42, 10 * scale * 0.35 * zoom))))
        metrics = QFontMetrics(font)
        while metrics.horizontalAdvance(text) > room and font.pixelSize() > 7:
            font.setPixelSize(font.pixelSize() - 1)
            metrics = QFontMetrics(font)
        painter.setFont(font)
        painter.setPen(QColor(colour))
        shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, int(room))
        painter.drawText(QRectF(1 + start, 1, room, across), Qt.AlignmentFlag.AlignCenter, shown)
    painter.setPen(QColor("#94A3B8"))
    painter.drawRect(QRectF(1, 1, width_px, across))
    painter.end()
    line = (f"About {size.spine_mm:g} mm thick for about {pages} pages"
            + (f" (drawn {zoom:.0f}× wider across so it can be read)." if zoom > 1.2 else ".")
            + ("" if size.spine_text_allowed else " Too thin for text: the spine stays blank."))
    return pixmap, line


def _tile(t) -> QPixmap:
    """A small picture of a style set: its front cover and an article page."""
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QPainter, QPen

    w, h = 150, 96
    pixmap = QPixmap(w, h)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    primary, accent, pale = QColor(t.primary), QColor(t.accent), QColor(t.pale)
    # front cover
    cover = QRectF(6, 6, 62, 84)
    light = t.cover_style == "minimal"
    p.fillRect(cover, QColor("#FFFFFF") if light else primary)
    if t.cover_style == "classic":
        p.fillRect(QRectF(6, 6, 62, 30), primary.darker(130))
        p.fillRect(QRectF(10, 34, 54, 1.5), accent)
    elif t.cover_style == "contemporary":
        p.fillRect(QRectF(6, 6, 10, 84), accent)
    elif t.cover_style == "research":
        p.fillRect(QRectF(6, 6, 62, 22), accent)
    elif t.cover_style == "heritage":
        p.setPen(QPen(accent, 1.2))
        p.drawRect(QRectF(9, 9, 56, 78))
        p.drawRect(QRectF(11.5, 11.5, 51, 73))
    elif t.cover_style == "photo":
        p.fillRect(QRectF(6, 6, 62, 62), primary.lighter(170))
        p.fillRect(QRectF(6, 68, 62, 22), primary)
    title = primary if light else QColor("#FFFFFF")
    p.fillRect(QRectF(16, 44 if t.cover_style != "photo" else 73, 42, 4), title)
    p.fillRect(QRectF(22, 51 if t.cover_style != "photo" else 80, 30, 2), accent)
    p.setPen(QPen(QColor("#9AA5B1"), 0.8))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawRect(cover)
    # article page
    page = QRectF(78, 6, 62, 84)
    p.fillRect(page, QColor("#FFFFFF"))
    p.drawRect(page)
    left = t.layout.get("title_alignment") == "left"
    heading = QColor(t.layout.get("heading_color", t.primary))
    x = 84 if left else 91
    p.fillRect(QRectF(x, 14, 36, 3.5), heading)
    p.fillRect(QRectF(x, 20, 24, 2), QColor("#888888"))
    if t.layout.get("abstract_style") == "shaded":
        p.fillRect(QRectF(83, 26, 52, 14), pale.darker(105) if t.pale != "#FFFFFF" else QColor("#EEEEEE"))
    else:
        p.fillRect(QRectF(83, 26, 52, 0.8), accent)
        p.fillRect(QRectF(83, 40, 52, 0.8), accent)
    columns = t.columns
    y = 45
    while y < 84:
        if columns == 2:
            p.fillRect(QRectF(83, y, 24.5, 1.4), QColor("#B0B0B0"))
            p.fillRect(QRectF(110.5, y, 24.5, 1.4), QColor("#B0B0B0"))
        else:
            p.fillRect(QRectF(83, y, 52, 1.4), QColor("#B0B0B0"))
        y += 4
    p.end()
    return pixmap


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
        template_box = QGroupBox("Style set")
        template_layout = QVBoxLayout(template_box)
        template_layout.addWidget(note("Click a style to see the complete look in the preview: front cover, "
                                       "back cover, spine and article pages. Everything can then be adjusted "
                                       "below. A style never changes the journal's details."))
        self.choice = QButtonGroup(self)
        self.choice.setExclusive(True)
        self.radios: dict[str, QToolButton] = {}
        gallery = QGridLayout()
        gallery.setSpacing(6)
        for n, t in enumerate(TEMPLATES.values()):
            tile = QToolButton()
            tile.setCheckable(True)
            tile.setText(t.name)
            tile.setToolTip(t.description)
            tile.setIcon(QIcon(_tile(t)))
            tile.setIconSize(QSize(150, 96))
            tile.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tile.setMinimumWidth(180)
            tile.setStyleSheet("QToolButton { padding: 4px; } QToolButton:checked { border: 2px solid #1F6FEB; "
                               "border-radius: 4px; background: #EAF2FF; }")
            tile.clicked.connect(lambda _=False, k=t.key: self.style_clicked(k))
            self.radios[t.key] = tile
            self.choice.addButton(tile)
            gallery.addWidget(tile, n // 2, n % 2)
        template_layout.addLayout(gallery)
        self.style_note = note("")
        template_layout.addWidget(self.style_note)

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
        self.contents_style = combo(list(CONTENTS_STYLES.items()))
        form.addRow("Contents page", self.contents_style)
        self.save_button = QPushButton("Save changes")
        self.save_button.clicked.connect(lambda: self.save())
        self.save_button.setVisible(False)       # changes are saved as they are made
        form.addRow(note("Type sizes, margins and headers: Layout screen. Cover pictures and printing: "
                         "Cover and print screen."))

        # ---------------------------------------------------------------- article first page
        first_box = QGroupBox("Article first page")
        first_form = QFormLayout(first_box)
        self.first_design = combo(list(FIRST_PAGE_DESIGNS.items()))
        self.authors_placement = combo(list(AUTHOR_PLACEMENTS.items()))
        first_form.addRow("Design", self.first_design)
        first_form.addRow("Authors and affiliations", self.authors_placement)
        self.table_style = combo(list(TABLE_STYLES.items()))
        self.table_style.setToolTip("One look for every data table in the issue. The header row repeats at the top "
                                    "of each page when a table runs on.")
        first_form.addRow("Tables", self.table_style)
        self.style_captions = QCheckBox("Style captions; keep each with its picture or table")
        self.style_captions.setToolTip("Recognises captions such as Figure 1, Fig. 2, Table 3, Chart, Plate, "
                                       "ചിത്രം 1, പട്ടിക 2, चित्र 1, सारणी 2; centres them, sets the label in bold "
                                       "and keeps each caption on the same page as its picture or table.")
        first_form.addRow(self.style_captions)
        self.first_show = {}
        show_grid = QGridLayout()
        for n, (key, label) in enumerate((("show_affiliations", "Affiliations"), ("show_orcid", "ORCID iDs"),
                                          ("show_email", "E-mail"), ("show_dates", "Received/accepted dates"),
                                          ("show_doi", "DOI"), ("show_abstract", "Abstract"),
                                          ("show_keywords", "Keywords"))):
            box = QCheckBox(label)
            self.first_show[key] = box
            show_grid.addWidget(box, n // 2, n % 2)
        first_form.addRow("Show", show_grid)
        self.cite_mla = QCheckBox("MLA 9")
        self.cite_apa = QCheckBox("APA 7")
        cite_row = QHBoxLayout()
        cite_row.addWidget(self.cite_mla)
        cite_row.addWidget(self.cite_apa)
        cite_row.addStretch()
        first_form.addRow("How to cite", cite_row)
        first_form.addRow(note("Tick one or both; the citation, with the page numbers, is printed under the "
                               "abstract on each article's first page."))
        self.citation_line = QCheckBox("Short line at the top: journal, volume, pages, DOI")
        first_form.addRow("Citation line", self.citation_line)

        # ---------------------------------------------------------------- small page logo
        logo_box = QGroupBox("Small logo on the pages")
        logo_form = QFormLayout(logo_box)
        self.logo_every = QCheckBox("On every page")
        self.logo_first = QCheckBox("On the first page of each article")
        self.logo_position = combo(list(LOGO_POSITIONS.items()))
        self.logo_size = QDoubleSpinBox()
        self.logo_size.setRange(2.5, 15)
        self.logo_size.setSingleStep(0.5)
        self.logo_size.setDecimals(1)
        self.logo_size.setSuffix(" mm")
        logo_form.addRow(self.logo_every)
        logo_form.addRow(self.logo_first)
        logo_form.addRow("Position", self.logo_position)
        logo_form.addRow("Size (height)", self.logo_size)
        self.logo_note = note("Uses the journal logo (Journal screen). 5 mm is about the height of two lines "
                              "of text; 2.5 mm is the smallest.")
        logo_form.addRow(self.logo_note)

        # ---------------------------------------------------------------- logo look
        look_box = QGroupBox("Logo colour and outline")
        look_form = QFormLayout(look_box)
        self.logo_outline = QCheckBox("Thin contrast outline (white on dark, black on light)")
        look_form.addRow(self.logo_outline)
        self.logo_colour: dict[str, object] = {}
        for place, label in LOGO_PLACES.items():
            box = combo(list(LOGO_COLOURS.items()) + [("custom", "Any colour…")])
            box.currentIndexChanged.connect(lambda _i, b=box: self.logo_colour_changed(b))
            self.logo_colour[place] = box
            look_form.addRow(label, box)
        look_form.addRow(note("The white square around the logo is removed automatically. 'Automatic' "
                              "makes a one-colour logo white on dark backgrounds and black on light ones."))

        # ---------------------------------------------------------------- cover
        cover_box = QGroupBox("Cover")
        cover_form = QFormLayout(cover_box)
        self.cover_style = combo(list(STYLE_NAMES.items()) + [("legacy", "Older design (made before 0.10)")])
        self.title_colour = QPushButton()
        self.title_colour.clicked.connect(lambda: self.pick_colour(self.title_colour, live=True))
        cover_form.addRow("Cover design", self.cover_style)
        cover_form.addRow("Title colour", self.title_colour)
        self.back_design = combo(list(BACK_DESIGNS.items()))
        self.back_logo = combo(list(BACK_LOGO_POSITIONS.items()))
        cover_form.addRow("Back cover design", self.back_design)
        cover_form.addRow("Logo on the back", self.back_logo)
        self.cover_parts = {}
        parts_grid = QGridLayout()
        for n, (key, label) in enumerate(COVER_PARTS.items()):
            box = QCheckBox(label.split(": ", 1)[1].split(" (")[0])
            box.setToolTip(label)
            self.cover_parts[key] = box
            if key == "front_logo":
                parts_grid.addWidget(QLabel("<b>Front cover</b>"), parts_grid.rowCount(), 0)
            if key == "back_about":
                parts_grid.addWidget(QLabel("<b>Back cover</b>"), parts_grid.rowCount(), 0)
            parts_grid.addWidget(box, parts_grid.rowCount(), 0)
        cover_form.addRow(parts_grid)

        # ---------------------------------------------------------------- spine
        spine_box = QGroupBox("Spine (glue binding)")
        spine_form = QFormLayout(spine_box)
        self.spine_title = combo([("full", "Full journal title"), ("short", "Short title"), ("none", "No title")])
        self.spine_volume = QCheckBox("Volume and issue number")
        self.spine_year = QCheckBox("Year")
        self.spine_logo = QCheckBox("Logo at the top")
        self.spine_background = QPushButton()
        self.spine_background.clicked.connect(lambda: self.pick_colour(self.spine_background, live=True))
        self.spine_text_colour = QPushButton()
        self.spine_text_colour.clicked.connect(lambda: self.pick_colour(self.spine_text_colour, live=True))
        self.spine_style = combo(list(SPINE_STYLE_NAMES.items()))
        spine_form.addRow("Spine design", self.spine_style)
        spine_form.addRow("Title", self.spine_title)
        spine_form.addRow("Also show", self.spine_volume)
        spine_form.addRow("", self.spine_year)
        spine_form.addRow("", self.spine_logo)
        self.spine_style_colour = QPushButton("Use the design's colour")
        self.spine_style_colour.clicked.connect(self._spine_style_colour)
        colour_row = QHBoxLayout()
        colour_row.addWidget(self.spine_background, 1)
        colour_row.addWidget(self.spine_style_colour)
        spine_form.addRow("Spine colour", colour_row)
        spine_form.addRow("Text colour", self.spine_text_colour)
        self.spine_own_text = QLineEdit()
        self.spine_own_text.setPlaceholderText("Empty: made from the choices above")
        self.spine_own_text.editingFinished.connect(lambda: self.changed("spread"))
        self.spine_own_text.textChanged.connect(lambda *_a: self.update_spine_sketch())
        spine_form.addRow("Own spine text (this issue)", self.spine_own_text)
        self.spine_sketch = QLabel()
        self.spine_sketch.setMinimumHeight(60)
        self.spine_sketch.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spine_sketch_note = note("")
        spine_form.addRow(heading_label("How the spine looks (head at the left, as read with the book lying "
                                        "face up)"))
        spine_form.addRow(self.spine_sketch)
        spine_form.addRow(self.spine_sketch_note)
        spine_form.addRow(note("The sketch follows every change at once; 'Whole cover with spine' shows the exact "
                               "result. An own spine text replaces the choices above for this issue only. "
                               "Thin spines stay blank."))

        left_content = QWidget()
        left = QVBoxLayout(left_content)
        left.setContentsMargins(0, 0, 6, 0)
        for box in (template_box, adjust_box, first_box, logo_box, look_box, cover_box, spine_box):
            left.addWidget(box)
        left.addStretch()
        # Long choices (design descriptions) must not make the panel wider than it is shown:
        # combo boxes shrink to the panel and show the full text when opened.
        from PySide6.QtWidgets import QComboBox, QFormLayout as _Form

        for box in left_content.findChildren(QComboBox):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(16)
            box.view().setMinimumWidth(box.view().sizeHintForColumn(0) + 24)
        for form_layout in left_content.findChildren(_Form):
            form_layout.setRowWrapPolicy(_Form.RowWrapPolicy.WrapLongRows)
        left_scroll = QScrollArea()
        left_scroll.setWidgetResizable(True)
        left_scroll.setWidget(left_content)
        left_scroll.setFixedWidth(450)
        left_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        # ---------------------------------------------------------------- right: real preview
        page_row = QHBoxLayout()
        self.page_group = QButtonGroup(self)
        self.page_buttons: dict[str, QToolButton] = {}
        for key, label in PAGES:
            button = QToolButton()
            short = {"look": "Whole look", "front_cover": "Front", "spread": "Cover + spine", "title_page": "Title page",
                     "contents": "Contents", "article_first": "Article p. 1", "article_next": "Article p. 2",
                     "back_cover": "Back"}
            button.setText(short.get(key, label))
            button.setToolTip(label)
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
        self.page_buttons["look"].setChecked(True)
        self.current_page = "look"
        state.journal_changed.connect(self.load)
        state.issue_changed.connect(self.load)

        # Live: every change is saved and the preview follows a moment later.
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(1200)
        self.timer.timeout.connect(self.update_preview)
        self._pending_page = ""
        live = [(w, "article_first") for w in (self.first_design, self.authors_placement, self.logo_position)]
        live += [(w, "spread") for w in (self.cover_style, self.spine_title, self.back_design, self.back_logo,
                                         self.spine_style)]
        live += [(self.contents_style, "contents")]
        live += [(w, "article_first") for w in (self.page_size, self.columns, self.reference_style,
                                                self.table_style)]
        for widget, page in live:
            widget.currentIndexChanged.connect(lambda *_a, p=page: self.changed(p))
        for widget in (self.body_font, self.heading_font):
            widget.currentFontChanged.connect(lambda *_a: self.changed("article_first"))
        for box in list(self.first_show.values()) + [self.cite_mla, self.cite_apa, self.citation_line, self.logo_every,
                                                     self.logo_first, self.style_captions]:
            box.toggled.connect(lambda *_a: self.changed("article_first"))
        for box in list(self.cover_parts.values()) + [self.spine_volume, self.spine_year, self.spine_logo,
                                                      self.logo_outline]:
            box.toggled.connect(lambda *_a: self.changed("spread"))
        self.logo_size.valueChanged.connect(lambda *_a: self.changed("article_first"))

    def changed(self, page: str = "") -> None:
        """A choice was changed: save it and update the preview shortly."""
        if self.loading:
            return
        self.save(preview=False)
        self.update_spine_sketch()
        self._pending_page = page or self._pending_page
        self.status.setText("Updating the preview…")
        self.timer.start()

    # ------------------------------------------------------------------ loading and saving

    def _set_colour(self, button: QPushButton, value: str) -> None:
        button.setProperty("colour", value)
        button.setText(value)
        text = "#000000" if QColor(value).lightness() > 150 else "#FFFFFF"
        button.setStyleSheet(f"background:{value}; color:{text};")

    def pick_colour(self, button: QPushButton, live: bool = True) -> None:
        chosen = QColorDialog.getColor(QColor(button.property("colour") or "#1F3A5F"), self)
        if chosen.isValid():
            self._set_colour(button, chosen.name().upper())
            if button is self.spine_background:
                button.setProperty("own", True)
            if live:
                self.changed("spread" if button in (self.title_colour, self.spine_background,
                                                    self.spine_text_colour) else "")

    def _spine_style_colour(self) -> None:
        self.spine_background.setProperty("own", False)
        if self.state.journal is not None:
            journal = self.state.journal.load_journal()
            journal.spine_style = self.spine_style.currentData() or "match"
            journal.cover_style = self.cover_style.currentData() or journal.cover_style
            self._set_colour(self.spine_background, spine_default_background(journal))
        self.changed("spread")

    def update_spine_sketch(self) -> None:
        """Draw the spine at once from the choices on screen (the exact one is in 'Whole cover with spine')."""
        try:
            pixmap, text = spine_sketch(self)
        except Exception as problem:     # a sketch must never stop the screen
            self.spine_sketch.clear()
            self.spine_sketch_note.setText(f"The spine sketch could not be drawn: {problem}")
            return
        self.spine_sketch.setPixmap(pixmap)
        self.spine_sketch_note.setText(text)

    def showEvent(self, event) -> None:
        """Always show the latest saved values (another screen may have changed them)."""
        super().showEvent(event)
        from ..common import has_unsaved

        if not has_unsaved(self):
            self.load()

    def load(self, *_args) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        self.setEnabled(journal_folder is not None)
        if journal_folder is None:
            return
        self.loading = True
        journal = journal_folder.load_journal()
        # The tile shows the style set really in use; none when the look was never chosen from a style set.
        chosen = getattr(journal, "style_set", "") or ""
        self.choice.setExclusive(False)
        for key, tile in self.radios.items():
            tile.setChecked(key == chosen)
        self.choice.setExclusive(True)
        self.style_note.setText("" if chosen in self.radios else
                                "No style set chosen yet: click one to apply its complete look.")
        set_combo(self.back_design, getattr(journal, "back_design", "style") or "style")
        set_combo(self.back_logo, getattr(journal, "back_logo_position", "none") or "none")
        self.logo_outline.setChecked(bool(getattr(journal, "logo_outline", True)))
        chosen = getattr(journal, "logo_colours", {}) or {}
        for place, box in self.logo_colour.items():
            value = chosen.get(place, "original")
            if box.findData(value) < 0:
                box.insertItem(box.count() - 1, value, value)
            set_combo(box, value)
        self._set_colour(self.primary, journal.design_primary_color)
        self._set_colour(self.accent, journal.design_accent_color)
        set_combo(self.reference_style, journal.reference_style)
        set_combo(self.cover_style, journal.cover_style)
        self._set_colour(self.title_colour, journal.cover_title_color or "#FFFFFF")
        for key, box in self.cover_parts.items():
            box.setChecked(bool(journal.cover_parts.get(key, True)))
        set_combo(self.spine_title, journal.spine_title)
        self.spine_volume.setChecked(journal.spine_show_volume)
        self.spine_year.setChecked(journal.spine_show_year)
        self.spine_logo.setChecked(journal.spine_show_logo)
        self.spine_own_text.setText(self.state.issue.load().cover.spine_text if self.state.issue else "")
        set_combo(self.spine_style, getattr(journal, "spine_style", "match") or "match")
        self._set_colour(self.spine_background, journal.spine_background or spine_default_background(journal))
        self.spine_background.setProperty("own", bool(journal.spine_background))
        self._set_colour(self.spine_text_colour, journal.spine_text_color or "#FFFFFF")
        has_logo = journal_folder.logo_path(journal) is not None
        self.logo_note.setText(("" if has_logo else "No journal logo yet: add it on the Journal screen. ")
                               + "5 mm is about the height of two lines of text; 2.5 mm is the smallest.")
        if issue_folder is not None:
            layout = issue_folder.load().layout
            set_combo(self.page_size, layout.page_size)
            set_combo(self.columns, str(layout.columns))
            self.body_font.setCurrentText(layout.body_font)
            self.heading_font.setCurrentText(layout.heading_font)
            set_combo(self.first_design, layout.first_page_design)
            set_combo(self.contents_style, getattr(layout, "contents_style", "dots") or "dots")
            set_combo(self.authors_placement, layout.authors_placement)
            set_combo(self.table_style, getattr(layout, "table_style", "shaded") or "shaded")
            self.style_captions.setChecked(bool(getattr(layout, "style_captions", True)))
            for key, box in self.first_show.items():
                box.setChecked(bool(getattr(layout, key)))
            self.cite_mla.setChecked(layout.cite_mla)
            self.citation_line.setChecked(layout.citation_line)
            self.cite_apa.setChecked(layout.cite_apa)
            self.logo_every.setChecked(layout.page_logo_every_page)
            self.logo_first.setChecked(layout.page_logo_first_page)
            set_combo(self.logo_position, layout.page_logo_position)
            self.logo_size.setValue(layout.page_logo_size_mm)
        self.loading = False
        self.update_spine_sketch()
        self.images = {}
        self.picture.clear()
        self.status.setText("Press 'Update preview' to see the pages.")

    def logo_colour_changed(self, box) -> None:
        if self.loading:
            return
        if box.currentData() == "custom":
            chosen = QColorDialog.getColor(QColor("#C62828"), self, "Logo colour")
            self.loading = True
            if chosen.isValid():
                value = chosen.name().upper()
                if box.findData(value) < 0:
                    box.insertItem(box.count() - 1, value, value)
                set_combo(box, value)
            else:
                set_combo(box, "original")
            self.loading = False
        self.changed("spread")

    def style_clicked(self, key: str) -> None:
        """A style tile was clicked: its look is applied at once (the journal's details never change)."""
        self.apply()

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
        journal = journal_folder.load_journal()
        settings = issue_folder.load() if issue_folder is not None else None
        apply_template(key, journal, settings, keep_details=True)
        if settings is not None and not settings.cover.front_image:     # a sample picture until one is chosen
            art = sample_cover_art(key, issue_folder.assets / f"cover_{key}.jpg")
            settings.cover.front_image = art.name
        journal_folder.save_journal(journal)
        if settings is not None:
            issue_folder.save(settings)
        self.state.journal_changed.emit()
        self.state.data_changed.emit()
        self._pending_page = "look"
        self.update_preview()

    def save(self, preview: bool = True) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        if journal_folder is None or self.loading:
            return
        journal = journal_folder.load_journal()
        journal.design_primary_color = self.primary.property("colour") or journal.design_primary_color
        journal.design_accent_color = self.accent.property("colour") or journal.design_accent_color
        journal.reference_style = self.reference_style.currentData() or journal.reference_style
        journal.cover_style = self.cover_style.currentData() or journal.cover_style
        journal.cover_title_color = self.title_colour.property("colour") or journal.cover_title_color
        journal.cover_parts = {key: box.isChecked() for key, box in self.cover_parts.items()}
        journal.spine_title = self.spine_title.currentData() or "full"
        journal.spine_show_volume = self.spine_volume.isChecked()
        journal.spine_show_year = self.spine_year.isChecked()
        journal.spine_show_logo = self.spine_logo.isChecked()
        journal.spine_style = self.spine_style.currentData() or "match"
        background = self.spine_background.property("colour") or ""
        journal.spine_background = background if self.spine_background.property("own") else ""
        journal.spine_text_color = self.spine_text_colour.property("colour") or "#FFFFFF"
        journal.back_design = self.back_design.currentData() or "style"
        journal.back_logo_position = self.back_logo.currentData() or "none"
        journal.logo_outline = self.logo_outline.isChecked()
        journal.logo_colours = {place: box.currentData() for place, box in self.logo_colour.items()
                                if box.currentData() and box.currentData() not in ("original", "custom")}
        journal_folder.save_journal(journal)
        if issue_folder is not None:
            settings = issue_folder.load()
            layout = settings.layout
            if self.page_size.currentData() and layout.page_size != self.page_size.currentData():
                from ...settings.models import LayoutSettings

                layout.page_size = self.page_size.currentData()
                layout.print_arrangement = "binding"   # a booklet choice was for the old size
                fresh = LayoutSettings.for_page_size(layout.page_size)     # sizes and margins to suit the page
                for key in ("body_pt", "line_pt", "title_pt", "subtitle_pt", "h1_pt", "h2_pt", "abstract_pt",
                            "ref_pt", "footnote_pt", "header_pt", "number_pt", "margin_top", "margin_bottom",
                            "margin_inside", "margin_outside"):
                    setattr(layout, key, getattr(fresh, key))
            layout.columns = int(self.columns.currentData() or 1)
            layout.body_font = self.body_font.currentText().strip() or layout.body_font
            layout.heading_font = self.heading_font.currentText().strip() or layout.heading_font
            layout.first_page_design = self.first_design.currentData() or "classic"
            layout.contents_style = self.contents_style.currentData() or "dots"
            layout.authors_placement = self.authors_placement.currentData() or "below_title"
            layout.table_style = self.table_style.currentData() or "shaded"
            layout.style_captions = self.style_captions.isChecked()
            for key, box in self.first_show.items():
                setattr(layout, key, box.isChecked())
            layout.cite_mla = self.cite_mla.isChecked()
            layout.citation_line = self.citation_line.isChecked()
            layout.cite_apa = self.cite_apa.isChecked()
            layout.page_logo_every_page = self.logo_every.isChecked()
            layout.page_logo_first_page = self.logo_first.isChecked()
            layout.page_logo_position = self.logo_position.currentData() or "top_outside"
            layout.page_logo_size_mm = self.logo_size.value()
            settings.cover.spine_text = self.spine_own_text.text().strip()
            settings.pages_up_to_date = False
            issue_folder.save(settings)
        self.state.data_changed.emit()
        if preview:
            self.update_preview()

    # ------------------------------------------------------------------ preview

    def update_preview(self) -> None:
        journal_folder, issue_folder = self.state.journal, self.state.issue
        if journal_folder is None or issue_folder is None:
            self.status.setText("Create an issue first to see the preview.")
            return
        if self.worker is not None and self.worker.isRunning():
            self.timer.start()          # try again when the running preview is done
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
        page = self._pending_page if self._pending_page in self.page_buttons else self.current_page
        self._pending_page = ""
        self.show_page(page)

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
