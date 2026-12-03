"""Layout screen (blueprint M8, M14): page size, fonts, sizes, margins, headers, numbering, parts."""

from __future__ import annotations

from html import escape

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFontComboBox, QFormLayout, QGridLayout, QGroupBox,
                               QHBoxLayout, QLabel, QPushButton, QScrollArea, QTabWidget, QTextBrowser,
                               QTextEdit, QVBoxLayout, QWidget)

from ...settings.defaults import PAGE_SIZE_CHOICES
from ...settings.models import ANY, LEFT, RIGHT, LayoutSettings
from ...settings.designs import palette
from ...settings.script_fonts import SUPPORTED_SCRIPTS, import_user_font
from ..common import AppState, info, int_spin, note, set_combo, spin

SIZES = [("body_pt", "Body text"), ("line_pt", "Body line spacing"), ("title_pt", "Article title"),
         ("subtitle_pt", "Subtitle"), ("h1_pt", "Heading 1"), ("h2_pt", "Heading 2"),
         ("abstract_pt", "Abstract and keywords"), ("ref_pt", "References"), ("footnote_pt", "Footnotes"),
         ("header_pt", "Header text"), ("number_pt", "Page number")]
MARGINS = [("margin_top", "Top"), ("margin_bottom", "Bottom"), ("margin_inside", "Inside (binding side)"),
           ("margin_outside", "Outside")]
PARTS = [("inside_front_cover", "Inside front cover"), ("title_page", "Title page"),
         ("imprint", "Copyright and imprint"), ("masthead", "Editorial board"),
         ("contents", "Contents"), ("article", "Each article"), ("author_index", "Author index (end)"),
         ("aims_scope", "Aims and scope (end)"), ("notes_for_authors", "Notes for authors (end)"),
         ("inside_back_cover", "Inside back cover")]
SIDES = [(RIGHT, "Right page"), (LEFT, "Left page"), (ANY, "Any page")]
HEADER_CHOICES = [("journal", "Journal short title"), ("article", "Article short title"), ("none", "Nothing")]
FONT_PROFILES = {
    "liberation": ("Liberation Serif", "Liberation Sans", "Noto Serif Malayalam"),
    "tinos": ("Tinos", "Arimo", "Noto Serif Malayalam"),
    "book": ("TeX Gyre Pagella", "TeX Gyre Heros", "Noto Serif Malayalam"),
    "modern": ("Gelasio", "Arimo", "Noto Serif Malayalam"),
    "indian": ("Noto Serif Malayalam", "Noto Sans Malayalam", "Noto Serif Malayalam"),
    "manjari": ("Liberation Serif", "Liberation Sans", "Manjari"),
}
FONT_PROFILE_LABELS = {
    "liberation": "Classic (Liberation)", "tinos": "Classic (Tinos / Arimo)",
    "book": "Book style (TeX Gyre)", "modern": "Modern (Gelasio / Arimo)",
    "indian": "Indian scripts (Noto Malayalam)",
    "manjari": "Indian scripts (Manjari)",
}


class ClickOnlyComboBox(QComboBox):
    """Do not let a mouse wheel over a closed dropdown silently change its value."""

    def wheelEvent(self, event) -> None:
        event.ignore()


class ClickOnlyFontComboBox(QFontComboBox):
    """Font dropdown with explicit selection only."""

    def wheelEvent(self, event) -> None:
        event.ignore()


def combo(items, current=""):
    box = ClickOnlyComboBox()
    for value, label in items:
        box.addItem(label, value)
    set_combo(box, current)
    return box


def font_box(name: str) -> QFontComboBox:
    box = ClickOnlyFontComboBox()
    box.setEditable(True)
    box.setCurrentText(name)
    return box


class LayoutScreen(QWidget):
    def __init__(self, state: AppState):
        super().__init__()
        self.state = state
        self._dirty = False
        self.page_size = combo(PAGE_SIZE_CHOICES)
        self.print_arrangement = combo([
            ("binding", "Use binding choice from Cover and print"),
            ("booklet_a4", "A5 booklet: two pages per A4 sheet"),
            ("booklet_a3", "A4 booklet: two pages per A3 sheet"),
        ])
        self.body_font = font_box("Liberation Serif")
        self.heading_font = font_box("Liberation Sans")
        self.indic_font = font_box("Noto Serif Malayalam")
        self.body_size = spin(11, 5, 40, 0.5, 1, " pt", click_only=True)
        self.script_choice = combo([(script, script) for script in SUPPORTED_SCRIPTS])
        self.script_font_choice = font_box("Noto Serif Malayalam")
        self.script_size_choice = spin(11, 5, 40, 0.5, 1, " pt", click_only=True)
        self.script_choice.currentIndexChanged.connect(self.show_script_font)
        map_font = QPushButton("Map font to script")
        map_font.clicked.connect(self.map_script_font)
        add_font = QPushButton("Add font file…")
        add_font.clicked.connect(self.add_font_file)
        font_mapping = QGroupBox("Language fonts")
        mapping_row = QHBoxLayout(font_mapping)
        mapping_row.addWidget(QLabel("Script"))
        mapping_row.addWidget(self.script_choice)
        mapping_row.addWidget(QLabel("Font"))
        mapping_row.addWidget(self.script_font_choice, 1)
        mapping_row.addWidget(QLabel("Body size"))
        mapping_row.addWidget(self.script_size_choice)
        mapping_row.addWidget(map_font)
        mapping_row.addWidget(add_font)
        self.font_profile = combo([("custom", "Custom fonts")] +
                                  [(key, label) for key, label in FONT_PROFILE_LABELS.items()])
        self.font_profile.currentIndexChanged.connect(self.apply_font_profile)
        page = QGroupBox("Page setup")
        page_form = QFormLayout(page)
        size_row = QHBoxLayout()
        size_row.addWidget(self.page_size)
        size_row.addStretch()
        page_form.addRow("Page size", size_row)
        page_form.addRow("Print arrangement", self.print_arrangement)
        page_form.addRow(note("Booklet choices place two pages side by side and use staple binding for print exports. "
                              "Choose A5 pages for an A4 sheet, or A4 pages for an A3 sheet. "
                              "‘Use binding choice’ follows the setting in Cover and print."))

        typography = QGroupBox("Issue-wide typography")
        typography_form = QFormLayout(typography)
        typography_form.addRow(note("These settings are in Layout → Issue-wide fonts. They apply to all Word articles, "
                                    "and to PDF articles after Step 2 in Review."))
        typography_form.addRow("Font profile", self.font_profile)
        typography_form.addRow("Body font (Latin text)", self.body_font)
        typography_form.addRow("Body text size", self.body_size)
        typography_form.addRow("Headings font", self.heading_font)
        typography_form.addRow("Default Indian-script font", self.indic_font)
        typography_form.addRow(font_mapping)
        self.enforce_typography = QCheckBox("Apply issue fonts and sizes to all imported Word articles")
        self.enforce_typography.setChecked(True)
        typography_form.addRow(self.enforce_typography)
        self.paragraph_alignment = combo([("left", "Left"), ("center", "Centre"),
                                          ("right", "Right"), ("justify", "Justified (both sides)")], "justify")
        self.paragraph_space_after = spin(0, 0, 48, 0.5, 1, " pt", click_only=True)
        typography_form.addRow("Body paragraph alignment", self.paragraph_alignment)
        typography_form.addRow("Space after paragraphs", self.paragraph_space_after)
        typography_form.addRow(note("Latin text uses Body font and Body text size. Select each additional script, "
                                    "then choose its font and body size. Bilingual articles can map both scripts. "
                                    "Alignment and paragraph spacing apply to article body text."))

        self.preview = QTextEdit()
        self.preview.setReadOnly(True)
        self.preview.setFixedHeight(150)
        self.preview.setStyleSheet("background: #ffffff;")
        typography_form.addRow("Typography preview", self.preview)

        self.sizes = {key: spin(8, 5, 40, 0.5, 1, " pt", click_only=True)
                      for key, _ in SIZES if key != "body_pt"}
        sizes = QGroupBox("Type sizes")
        grid = QGridLayout(sizes)
        self.restore_defaults_button = QPushButton("Restore default sizes and margins")
        self.restore_defaults_button.setToolTip("Restore the standard values for the selected page size and save them.")
        self.restore_defaults_button.clicked.connect(self.reset_profile)
        grid.addWidget(note("Point sizes change by typing a value or clicking the arrows."), 0, 0, 1, 4)
        grid.addWidget(self.restore_defaults_button, 0, 4, 1, 2)
        for n, (key, label) in enumerate((item for item in SIZES if item[0] != "body_pt")):
            row = n // 2 + 1
            grid.addWidget(QLabel(label), row, (n % 2) * 2)
            grid.addWidget(self.sizes[key], row, (n % 2) * 2 + 1)

        self.margins = {key: spin(15, 0, 80, 0.5, 1, " mm", click_only=True) for key, _ in MARGINS}
        margins = QGroupBox("Margins (mirrored: the inside margin is on the binding side)")
        margin_row = QHBoxLayout(margins)
        for key, label in MARGINS:
            margin_row.addWidget(QLabel(label))
            margin_row.addWidget(self.margins[key])

        headers = QGroupBox("Headers and page numbers")
        header_form = QFormLayout(headers)
        self.header_on = QCheckBox("Print running headers")
        self.header_left = combo(HEADER_CHOICES)
        self.header_right = combo(HEADER_CHOICES)
        self.citation = QCheckBox("Citation line (journal, volume, pages, DOI) on each article's first page")
        self.number_position = combo([("outside", "Outside corner"), ("centre", "Centre")])
        self.roman = QCheckBox("Front matter in roman numerals (i, ii, iii)")
        self.first_arabic = int_spin(1, 1, 9999)
        self.blank_text = QCheckBox("Print 'This page intentionally left blank' on blank pages")
        self.restore_headers_button = QPushButton("Restore header defaults")
        self.restore_headers_button.setToolTip("Restore the default headers, citation and page-number settings.")
        self.restore_headers_button.clicked.connect(self.reset_headers)
        header_form.addRow(self.header_on)
        header_form.addRow("Left pages show", self.header_left)
        header_form.addRow("Right pages show", self.header_right)
        header_form.addRow(note("Article opening pages show the journal name only; the article title stays in the page body."))
        header_form.addRow(self.citation)
        header_form.addRow("Page number position", self.number_position)
        header_form.addRow(self.roman)
        header_form.addRow("First article starts at page", self.first_arabic)
        header_form.addRow(self.blank_text)
        header_form.addRow(self.restore_headers_button)

        parts = QGroupBox("Parts of the issue and the side each starts on")
        parts_grid = QGridLayout(parts)
        self.part_on: dict[str, QCheckBox] = {}
        self.part_side = {}
        for n, (key, label) in enumerate(PARTS):
            if key == "article":
                parts_grid.addWidget(QLabel(label), n, 0)
            else:
                self.part_on[key] = QCheckBox(label)
                parts_grid.addWidget(self.part_on[key], n, 0)
            self.part_side[key] = combo(SIDES)
            parts_grid.addWidget(self.part_side[key], n, 1)
        parts_grid.addWidget(note("A blank page is added whenever a part would start on the wrong side. "
                                  "Each article's own setting (Edit details) can override 'Each article'."),
                             len(PARTS), 0, 1, 2)

        page_preview_group = QGroupBox("Live page preview")
        preview_layout = QVBoxLayout(page_preview_group)
        self.preview_element = combo([
            ("front_cover", "Front cover"), ("back_cover", "Back cover"),
            ("title_page", "Title page"), ("imprint", "Copyright and imprint"),
            ("masthead", "Editorial board"), ("contents", "Contents"), ("article", "Article page"),
            ("aims_scope", "Aims and scope"), ("notes_for_authors", "Notes for authors"),
            ("inside_front_cover", "Inside front cover"), ("inside_back_cover", "Inside back cover"),
        ])
        self.page_preview = QTextBrowser()
        self.page_preview.setMinimumHeight(430)
        self.page_preview.setMaximumWidth(520)
        self.page_preview.setStyleSheet("background: #e7edf4; border: 0;")
        preview_layout.addWidget(self.preview_element)
        preview_layout.addWidget(self.page_preview)
        self.preview_element.currentIndexChanged.connect(self.update_page_preview)
        for check in self.part_on.values():
            check.toggled.connect(self.update_page_preview)

        save = QPushButton("Save layout")
        save.setDefault(True)
        save.clicked.connect(self.save)

        self.dirty = QLabel("")
        self.dirty.setStyleSheet("color: #b45309; font-weight: 600;")

        def scroll_tab(*boxes: QWidget) -> QScrollArea:
            inner = QWidget()
            inner_layout = QVBoxLayout(inner)
            for box in boxes:
                inner_layout.addWidget(box)
            inner_layout.addStretch()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setWidget(inner)
            return scroll

        tabs = QTabWidget()
        tabs.setDocumentMode(True)
        tabs.addTab(scroll_tab(page, typography, sizes), "Page and fonts")
        tabs.addTab(scroll_tab(margins, headers), "Margins and headers")
        tabs.addTab(scroll_tab(parts, page_preview_group), "Page parts")
        bottom = QHBoxLayout()
        bottom.addWidget(self.dirty)
        bottom.addWidget(note("Layout settings belong to the open issue. Articles are laid out again on the next "
                              "preview or export."), 1)
        bottom.addWidget(save)
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addLayout(bottom)

        for widget in (
            self.page_size, self.print_arrangement, self.font_profile, self.body_font, self.heading_font, self.indic_font,
            self.paragraph_alignment, self.header_on, self.citation, self.roman, self.blank_text,
        ):
            try:
                widget.currentIndexChanged.connect(self._mark_dirty)
                widget.currentIndexChanged.connect(self.update_page_preview)
            except AttributeError:
                widget.toggled.connect(self._mark_dirty)
                widget.toggled.connect(self.update_page_preview)
        for widget in [self.body_size, self.paragraph_space_after, *self.sizes.values(), *self.margins.values()]:
            widget.valueChanged.connect(self._mark_dirty)
            widget.valueChanged.connect(self.update_page_preview)
        self.first_arabic.valueChanged.connect(self._mark_dirty)
        self.number_position.currentIndexChanged.connect(self._mark_dirty)
        self.number_position.currentIndexChanged.connect(self.update_page_preview)
        self.header_left.currentIndexChanged.connect(self._mark_dirty)
        self.header_right.currentIndexChanged.connect(self._mark_dirty)
        for box in self.part_on.values():
            box.toggled.connect(self._mark_dirty)
            box.toggled.connect(self.update_page_preview)
        for box in self.part_side.values():
            box.currentIndexChanged.connect(self._mark_dirty)

        for widget in (self.page_size, self.body_font, self.heading_font, self.indic_font):
            widget.currentIndexChanged.connect(self.update_preview)
        self.paragraph_alignment.currentIndexChanged.connect(self.update_preview)
        self.body_size.valueChanged.connect(self.update_preview)
        self.paragraph_space_after.valueChanged.connect(self.update_preview)
        for widget in self.sizes.values():
            widget.valueChanged.connect(self.update_preview)

        state.issue_changed.connect(self.load)
        state.journal_changed.connect(self.update_page_preview)
        state.data_changed.connect(self.update_page_preview)

    def _mark_dirty(self, *_args) -> None:
        self._dirty = True
        self.dirty.setText("Unsaved changes")

    def update_preview(self, *_args) -> None:
        try:
            body_font = self.body_font.currentText().strip() or "Serif"
            heading_font = self.heading_font.currentText().strip() or body_font
            body_pt = self.body_size.value()
            h1_pt = self.sizes["h1_pt"].value()
            alignment = self.paragraph_alignment.currentData() or "justify"
            spacing = self.paragraph_space_after.value()
        except Exception:
            return
        html = (
            f"<div style='font-family:{heading_font}; font-size:{h1_pt}pt; font-weight:600'>Sample Heading</div>"
            f"<div style='font-family:{body_font}; font-size:{body_pt}pt; text-align:{alignment}; "
            f"margin-bottom:{spacing}pt'>"
            "Sample body text shows the chosen fonts and sizes. "
            "This is only a preview; final layout is produced by LibreOffice.</div>"
        )
        self.preview.setHtml(html)

    def update_page_preview(self, *_args) -> None:
        issue_folder = self.state.issue
        journal_folder = self.state.journal
        if issue_folder is None or journal_folder is None:
            self.page_preview.setHtml("<p>Open a journal issue to preview its pages.</p>")
            return
        settings = issue_folder.load()
        journal = journal_folder.load_journal()
        selected = self.preview_element.currentData()
        enabled = settings.layout.parts_on.get(selected, True)
        if selected in self.part_on:
            enabled = self.part_on[selected].isChecked()
        esc = lambda value: escape(str(value or ""))
        body_font = esc(self.body_font.currentText() or settings.layout.body_font)
        heading_font = esc(self.heading_font.currentText() or settings.layout.heading_font)
        size = self.body_size.value()
        alignment = self.paragraph_alignment.currentData() or "justify"
        paragraph_spacing = self.paragraph_space_after.value()
        primary, accent, pale = palette(journal)
        logo = journal_folder.logo_path(journal)
        logo_html = (f"<img src='{logo.resolve().as_uri()}' style='max-width:110px; max-height:70px; margin:8px 0 18px'>"
                     if logo and logo.is_file() and selected == "title_page" else "")
        articles = issue_folder.load_articles(settings)
        if selected == "front_cover":
            contents = (f"<div class='cover-mark'>[JOURNAL LOGO]</div><h1>{esc(journal.title)}</h1>"
                        f"<h2>{esc(settings.title or journal.cover_tagline)}</h2>"
                        f"<p>Volume {settings.volume} · Issue {settings.number} · {esc(settings.month)} {settings.year}</p>"
                        f"<p>{esc(journal.print_issn)}</p><div class='publisher'>{esc(journal.publisher)}</div>")
        elif selected == "back_cover":
            contents = (f"<h2>{esc(journal.title)}</h2><p>{esc(journal.back_cover_text or journal.aims_scope)}</p>"
                        f"<p><b>Submit your work</b><br>{esc(journal.website)}</p>"
                        f"<p>{esc(journal.publisher)} · {esc(journal.email)}</p>")
        elif selected == "title_page":
            issn = " · ".join(value for value in (
                f"Print ISSN {journal.print_issn}" if journal.print_issn else "",
                f"Online ISSN {journal.e_issn}" if journal.e_issn else "") if value)
            contents = (f"{logo_html}<h1>{esc(journal.title)}</h1>"
                        f"<h2>{esc(settings.title)}</h2>"
                        f"<p>{esc(journal.cover_tagline)}</p>"
                        f"<p>Volume {settings.volume} · Issue {settings.number} · {esc(settings.month)} {settings.year}</p>"
                        f"<p>{esc(issn)}</p><div class='publisher'>{esc(journal.publisher)}</div>")
        elif selected == "imprint":
            contents = (f"<h2>{esc(journal.title)}</h2><p>{esc(journal.frequency)} journal · "
                        f"Volume {settings.volume} · Issue {settings.number} · {settings.year}</p>"
                        f"<p>{esc(journal.publisher)}<br>{esc(journal.address)}</p>"
                        f"<p><b>Contact</b><br>{esc(journal.website)}<br>{esc(journal.email)}</p>"
                        f"<p>{esc(journal.copyright_text)}</p><p>{esc(journal.licence)}</p>")
        elif selected == "masthead":
            people = ([f"<li><b>{esc(journal.editor_in_chief)}</b> — Editor-in-Chief</li>"
                       if journal.editor_in_chief else ""] +
                      [f"<li>{esc(name)} — Editor</li>" for name in journal.editors] +
                      [f"<li>{esc(person.name)} — {esc(person.role)} · {esc(person.institution)}</li>"
                       for person in journal.board])
            contents = (f"<h2>{esc(journal.title)}</h2><h3>{esc(journal.editorial_heading or 'Editorial Board')}</h3>"
                        f"<ul>{''.join(people)}</ul>")
        elif selected == "contents":
            rows = "".join(f"<li>{esc(article.title or article.source_name)}"
                           f"<br><small>{esc(', '.join(article.authors))}</small></li>" for article in articles)
            contents = (f"<h2>{esc(journal.contents_heading or 'Contents')}</h2>"
                        f"<p>Volume {settings.volume} · Issue {settings.number}</p><ol>{rows}</ol>")
        elif selected == "article":
            article = next((a for a in articles if a.include), None)
            title = article.title if article else "Sample article title"
            authors = ", ".join(article.authors) if article else "Author Name"
            contents = (f"<h2>{esc(title)}</h2><p class='byline'>{esc(authors)}</p>"
                        "<h3>Abstract</h3><p>Abstract text appears here in the selected body font and size.</p>"
                        "<h3>Introduction</h3><p>Article text begins here. This preview shows the page structure "
                        "and typography; the final article is laid out from the submitted manuscript.</p>")
        elif selected == "aims_scope":
            contents = f"<h2>Aims and Scope</h2><p>{esc(journal.aims_scope)}</p>"
        elif selected == "notes_for_authors":
            contents = f"<h2>Notes for Authors</h2><p>{esc(journal.notes_for_authors)}</p>"
        else:
            text = settings.inside_front_cover if selected == "inside_front_cover" else settings.inside_back_cover
            contents = f"<p>{esc(text) if text else 'Inside-cover notes or advertising appear here.'}</p>"
        status = "" if enabled else "<p class='status'>This page is currently turned off in Page parts.</p>"
        margin_top = max(10, min(50, int(self.margins["margin_top"].value() * 1.1)))
        margin_bottom = max(10, min(50, int(self.margins["margin_bottom"].value() * 1.1)))
        margin_inside = max(10, min(50, int(self.margins["margin_inside"].value() * 1.1)))
        margin_outside = max(10, min(50, int(self.margins["margin_outside"].value() * 1.1)))
        page_header = (f"<div class='page-header'>{esc(journal.short_title)}"
                       f"<span>{esc(settings.title or 'Current issue')}</span></div>"
                       if self.header_on.isChecked() and selected not in ("front_cover", "back_cover", "title_page",
                                                                            "inside_front_cover") else "")
        page_number = ("<div class='page-number'>1</div>"
                       if selected not in ("front_cover", "back_cover", "title_page", "inside_front_cover") else "")
        preview_bg = primary if selected == "front_cover" else pale if selected == "back_cover" else "#ffffff"
        preview_fg = "#ffffff" if selected == "front_cover" else "#1f2937"
        preview_heading = "#ffffff" if selected == "front_cover" else primary
        html = ("<html><body style='background:#e7edf4; margin:12px;'>"
                f"<article style='box-sizing:border-box; width:300px; min-height:390px; margin:auto; "
                f"padding:{margin_top}px {margin_outside}px {margin_bottom}px {margin_inside}px; "
                f"background:{preview_bg}; color:{preview_fg}; border-bottom:5px solid {accent}; "
                f"box-shadow:0 2px 8px #94a3b8; font-family:{body_font}; font-size:{size}pt; "
                f"line-height:1.4; text-align:{alignment};'>"
                f"<style>p{{margin-bottom:{paragraph_spacing}pt}} h1,h2,h3{{font-family:{heading_font};text-align:center;color:{preview_heading}}} h1{{font-size:1.45em}} "
                "h2{font-size:1.2em} h3{font-size:1em} .publisher{text-align:center;margin-top:55px} "
                ".byline{text-align:center;font-style:italic} .status{color:#b45309;font-size:9pt} "
                ".page-header{font-size:8pt;border-bottom:1px solid #94a3b8;padding-bottom:8px;margin-bottom:18px} "
                ".page-header span{float:right} .page-number{position:absolute;bottom:20px;right:24px;font-size:9pt}"
                f"</style>{status}{page_header}{contents}{page_number}</article></body></html>")
        self.page_preview.setHtml(html)

    def show_settings(self, l: LayoutSettings) -> None:
        set_combo(self.page_size, l.page_size)
        set_combo(self.print_arrangement, l.print_arrangement)
        self.body_font.setCurrentText(l.body_font)
        self.heading_font.setCurrentText(l.heading_font)
        self.indic_font.setCurrentText(l.indic_font)
        self.body_size.setValue(l.body_pt)
        set_combo(self.paragraph_alignment, l.paragraph_alignment)
        self.paragraph_space_after.setValue(l.paragraph_space_after_pt)
        self.enforce_typography.setChecked(l.enforce_journal_typography)
        self.show_script_font()
        profile = next((key for key, fonts in FONT_PROFILES.items()
                        if fonts == (l.body_font, l.heading_font, l.indic_font)), "custom")
        set_combo(self.font_profile, profile)
        for key, box in self.sizes.items():
            box.setValue(getattr(l, key))
        for key, box in self.margins.items():
            box.setValue(getattr(l, key))
        self.header_on.setChecked(l.header_on)
        set_combo(self.header_left, l.header_left)
        set_combo(self.header_right, l.header_right)
        self.citation.setChecked(l.citation_line)
        set_combo(self.number_position, l.number_position)
        self.roman.setChecked(l.roman_front_matter)
        self.first_arabic.setValue(l.first_arabic_page)
        self.blank_text.setChecked(l.blank_page_text)
        self.update_page_preview()
        for key, box in self.part_on.items():
            box.setChecked(bool(l.parts_on.get(key, False)))
        for key, box in self.part_side.items():
            set_combo(box, l.starts_on.get(key, RIGHT))
        self._dirty = False
        self.dirty.setText("")
        self.update_preview()

    def apply_font_profile(self) -> None:
        profile = FONT_PROFILES.get(self.font_profile.currentData())
        if profile:
            self.body_font.setCurrentText(profile[0])
            self.heading_font.setCurrentText(profile[1])
            self.indic_font.setCurrentText(profile[2])

    def show_script_font(self, *_args) -> None:
        if self.state.issue is None:
            return
        settings = self.state.issue.load().layout
        script = self.script_choice.currentData()
        font = settings.script_fonts.get(script, settings.indic_font if script == "Malayalam" else
                                         f"Noto Serif {script}")
        self.script_font_choice.setCurrentText(font)
        self.script_size_choice.setValue(settings.script_sizes.get(script, settings.body_pt))

    def map_script_font(self) -> None:
        if self.state.issue is None:
            return
        script = self.script_choice.currentData()
        font = self.script_font_choice.currentText().strip()
        if not font:
            info(self, "Choose a font", "Enter or select a font family before mapping it.")
            return
        settings = self.state.issue.load()
        settings.layout.script_fonts[script] = font
        settings.layout.script_sizes[script] = self.script_size_choice.value()
        if script == "Malayalam":
            settings.layout.indic_font = font
        self.state.issue.save(settings)
        self.state.data_changed.emit()
        info(self, "Language style saved", f"{font} at {self.script_size_choice.value():g} pt will be used "
                                                f"for {script} text in generated pages.")

    def add_font_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Add a font file", "",
                                              "Font files (*.otf *.ttf *.ttc)")
        if not path:
            return
        try:
            family, _installed_path = import_user_font(path)
        except (OSError, ValueError, RuntimeError) as exc:
            info(self, "Could not add font", str(exc))
            return
        self.script_font_choice.setCurrentText(family)
        self.map_script_font()

    def load(self) -> None:
        self.setEnabled(self.state.issue is not None)
        if self.state.issue is not None:
            self.show_settings(self.state.issue.load().layout)

    def collect(self) -> LayoutSettings:
        l = self.state.issue.load().layout
        l.page_size = self.page_size.currentData()
        l.print_arrangement = self.print_arrangement.currentData()
        l.body_font = self.body_font.currentText().strip() or l.body_font
        l.heading_font = self.heading_font.currentText().strip() or l.heading_font
        l.indic_font = self.indic_font.currentText().strip() or l.indic_font
        l.body_pt = self.body_size.value()
        l.paragraph_alignment = self.paragraph_alignment.currentData() or "justify"
        l.paragraph_space_after_pt = self.paragraph_space_after.value()
        l.enforce_journal_typography = self.enforce_typography.isChecked()
        for key, box in self.sizes.items():
            setattr(l, key, box.value())
        for key, box in self.margins.items():
            setattr(l, key, box.value())
        l.header_on = self.header_on.isChecked()
        l.header_left = self.header_left.currentData()
        l.header_right = self.header_right.currentData()
        l.citation_line = self.citation.isChecked()
        l.number_position = self.number_position.currentData()
        l.roman_front_matter = self.roman.isChecked()
        l.first_arabic_page = self.first_arabic.value()
        l.blank_page_text = self.blank_text.isChecked()
        l.parts_on = {key: box.isChecked() for key, box in self.part_on.items()}
        l.starts_on = {key: box.currentData() for key, box in self.part_side.items()}
        return l

    def save(self) -> None:
        if self.state.issue is None:
            return
        arrangement = self.print_arrangement.currentData()
        page_size = self.page_size.currentData()
        if arrangement == "booklet_a4" and page_size != "A5":
            info(self, "Booklet page size", "Choose A5 page size for a booklet printed two-up on A4 sheets.")
            return
        if arrangement == "booklet_a3" and page_size != "A4":
            info(self, "Booklet page size", "Choose A4 page size for a booklet printed two-up on A3 sheets.")
            return
        s = self.state.issue.load()
        new = self.collect()
        if new.first_arabic_page % 2 == 0 and new.starts_on.get("article") == RIGHT:
            info(self, "Page numbers", "Articles start on right-hand pages, which carry odd numbers. "
                                       "An even first page number will put odd numbers on left pages.")
        s.layout = new
        s.pages_up_to_date = False
        self.state.issue.save(s)
        self.state.data_changed.emit()
        self.state.message.emit("Layout saved")
        self._dirty = False
        self.dirty.setText("")
        info(self, "Saved", "Layout saved.")

    def reset_profile(self) -> None:
        if self.state.issue is None:
            return
        size = self.page_size.currentData()
        settings = self.state.issue.load()
        fresh = LayoutSettings.for_page_size(size)
        # Preserve fonts, headers and page rules; restore only typography and margins.
        settings.layout.page_size = size
        for key, _ in SIZES + MARGINS:
            setattr(settings.layout, key, getattr(fresh, key))
        self.state.issue.save(settings)
        self.show_settings(settings.layout)
        self.state.data_changed.emit()
        info(self, "Defaults restored", f"Default type sizes and margins for {size} have been restored and saved.")

    def reset_headers(self) -> None:
        defaults = LayoutSettings()
        self.header_on.setChecked(defaults.header_on)
        set_combo(self.header_left, defaults.header_left)
        set_combo(self.header_right, defaults.header_right)
        self.citation.setChecked(defaults.citation_line)
        set_combo(self.number_position, defaults.number_position)
        self.roman.setChecked(defaults.roman_front_matter)
        self.first_arabic.setValue(defaults.first_arabic_page)
        self.blank_text.setChecked(defaults.blank_page_text)
        self._mark_dirty()
