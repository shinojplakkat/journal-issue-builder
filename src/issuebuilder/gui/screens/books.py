"""Book Publishing screen: create edited books and compile submitted chapters."""
from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QFontComboBox,
                               QScrollArea, QStackedWidget, QTabWidget, QTextEdit, QVBoxLayout, QWidget)

from ...books.export import export_book
from ...books.models import Contributor, isbn13_valid
from ...books.storage import BookFolder, BookLibrary
from ...books.layout import TRIM_SIZE_CHOICES
from ...books.layout import trim_size_mm
from ..common import AppState, ClickOnlyComboBox, ClickOnlySpinBox, Worker, combo, error, info, note, open_folder, set_combo, spin

CHAPTER_SUFFIXES = {".doc", ".docx", ".odt", ".rtf", ".pdf"}


class NewBookDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create a book")
        form = QFormLayout(self)
        self.title = QLineEdit()
        self.kind = ClickOnlyComboBox(); self.kind.addItem("Edited volume", "edited"); self.kind.addItem("Authored monograph", "monograph")
        form.addRow("Book title", self.title); form.addRow("Book type", self.kind)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject); form.addRow(buttons)


class ChapterDropTable(QTableWidget):
    """Chapter list that accepts manuscript files dropped from the file manager."""

    def __init__(self, on_drop, *args):
        super().__init__(*args)
        self.on_drop = on_drop
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()]
            files = []
            for path in paths:
                if path.is_dir():
                    files.extend(sorted(item for item in path.iterdir()
                                        if item.is_file() and item.suffix.lower() in CHAPTER_SUFFIXES))
                else:
                    files.append(path)
            event.acceptProposedAction()
            self.on_drop(files)
        else:
            super().dropEvent(event)


class ClickOnlyFontComboBox(QFontComboBox):
    def wheelEvent(self, event) -> None:
        event.ignore()


class BooksScreen(QWidget):
    book_changed = Signal(str)

    def __init__(self, settings, state: AppState | None = None):
        super().__init__()
        self.settings = settings
        self.state = state
        self.library: BookLibrary | None = None
        self.folder: BookFolder | None = None
        self.worker: Worker | None = None
        root = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.location = QLabel("No book library selected")
        choose = QPushButton("Choose book library…"); choose.clicked.connect(self.choose_library)
        new = QPushButton("New book…"); new.clicked.connect(self.new_book)
        self.books = ClickOnlyComboBox(); self.books.currentIndexChanged.connect(self.select_book)
        bar.addWidget(self.location, 1); bar.addWidget(choose); bar.addWidget(new); root.addLayout(bar)
        root.addWidget(QLabel("Book:") ); root.addWidget(self.books)

        self.stack = QStackedWidget()
        self.empty_state = QWidget()
        empty_layout = QVBoxLayout(self.empty_state)
        empty_layout.addStretch()
        empty_layout.addWidget(QLabel("<b>No book yet.</b>"), 0, Qt.AlignmentFlag.AlignHCenter)
        hint = QLabel("Use <b>New book…</b> or <b>Choose book library…</b> at the top right.<br>"
                      "A book library is a folder that holds your book projects.")
        hint.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addWidget(hint, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch()

        self.tabs = QTabWidget()
        details_content = QWidget(); self._build_details(details_content)
        chapters_content = QWidget(); self._build_chapters(chapters_content)
        self.details = QScrollArea(); self.details.setWidgetResizable(True); self.details.setWidget(details_content)
        layout_content = QWidget(); self._build_book_layout(layout_content)
        self.book_layout = QScrollArea(); self.book_layout.setWidgetResizable(True); self.book_layout.setWidget(layout_content)
        self.chapters = QScrollArea(); self.chapters.setWidgetResizable(True); self.chapters.setWidget(chapters_content)
        self.matter = QWidget(); self._build_matter(self.matter)
        self.tabs.addTab(self.details, "Book details")
        self.tabs.addTab(self.book_layout, "Book layout and fonts")
        self.tabs.addTab(self.chapters, "Chapters")
        self.tabs.addTab(self.matter, "Front and back matter")

        self.stack.addWidget(self.empty_state)
        self.stack.addWidget(self.tabs)
        root.addWidget(self.stack, 1)
        footer = QHBoxLayout()
        self.export_button = QPushButton("Build book PDF"); self.export_button.clicked.connect(self.export)
        open_output = QPushButton("Open output folder"); open_output.clicked.connect(self.open_output)
        self.status = QLabel("Create or open a book to begin.")
        footer.addWidget(self.export_button); footer.addWidget(open_output); footer.addWidget(self.status, 1)
        root.addLayout(footer)
        saved = self.settings.value("book_library", "")
        if saved and Path(saved).is_dir(): self.set_library(Path(saved))
        if self.state is not None:
            self.state.journal_changed.connect(self.update_journal_logo_option)
            self.state.data_changed.connect(self.update_journal_logo_option)
        self.update_journal_logo_option()
        self._update_view()

    def _build_details(self, parent: QWidget):
        layout = QVBoxLayout(parent); form = QFormLayout()
        self.fields = {}
        labels = [("title", "Title"), ("subtitle", "Subtitle"), ("publisher", "Publisher"),
                  ("publisher_address", "Publisher address"), ("publication_place", "Place of publication"),
                  ("isbn_print", "ISBN (print)"), ("isbn_ebook", "ISBN (digital)"),
                  ("edition", "Edition"), ("language", "Language"), ("subject", "Subject"),
                  ("series_title", "Series"), ("series_number", "Series number"), ("price", "Price"),
                  ("copyright_holder", "Copyright holder"), ("copyright_statement", "Copyright statement")]
        for key, label in labels:
            field = QLineEdit(); self.fields[key] = field; form.addRow(label, field)
        self.year = ClickOnlySpinBox(); self.year.setRange(1450, 2200); form.addRow("Publication year", self.year)
        self.copyright_year = ClickOnlySpinBox(); self.copyright_year.setRange(1450, 2200); form.addRow("Copyright year", self.copyright_year)
        self.logo_position = combo([("top_left", "Top left"), ("top_right", "Top right"),
                                    ("middle", "Middle"), ("watermark", "Watermark")])
        self.logo_label = QLabel("No logo selected")
        logo_row = QHBoxLayout()
        self.use_journal_logo_button = QPushButton("Use journal logo")
        self.use_journal_logo_button.clicked.connect(self.use_journal_logo)
        logo_button = QPushButton("Choose a different logo…"); logo_button.clicked.connect(self.choose_logo)
        remove_logo = QPushButton("Remove"); remove_logo.clicked.connect(self.remove_logo)
        logo_row.addWidget(self.use_journal_logo_button); logo_row.addWidget(logo_button)
        logo_row.addWidget(remove_logo); logo_row.addWidget(self.logo_label, 1)
        form.addRow("Book cover logo", logo_row)
        form.addRow("Logo placement", self.logo_position)
        self.contributors = QTableWidget(0, 5); self.contributors.setHorizontalHeaderLabels(["Name", "Role", "Affiliation", "Email", "ORCID"])
        self.contributors.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        add = QPushButton("Add contributor"); add.clicked.connect(lambda: self.contributors.insertRow(self.contributors.rowCount()))
        remove = QPushButton("Remove selected"); remove.clicked.connect(lambda: self.contributors.removeRow(self.contributors.currentRow()) if self.contributors.currentRow() >= 0 else None)
        layout.addLayout(form)
        layout.addWidget(QLabel("Editors, authors and other contributors"))
        layout.addWidget(self.contributors, 1)
        row=QHBoxLayout(); row.addWidget(add); row.addWidget(remove); save=QPushButton("Save book details"); save.clicked.connect(self.save_details); row.addStretch(); row.addWidget(save); layout.addLayout(row)

    def _build_book_layout(self, parent: QWidget):
        layout = QVBoxLayout(parent)
        form = QFormLayout()
        self.page_size = combo(TRIM_SIZE_CHOICES, "A5")
        form.addRow("Book page size", self.page_size)
        self.margin_top = spin(20, 0, 80, 1, 1, " mm")
        self.margin_bottom = spin(20, 0, 80, 1, 1, " mm")
        self.margin_inside = spin(22, 0, 80, 1, 1, " mm")
        self.margin_outside = spin(18, 0, 80, 1, 1, " mm")
        margins = QHBoxLayout()
        for label, control in (("Top", self.margin_top), ("Bottom", self.margin_bottom),
                               ("Inside / binding", self.margin_inside), ("Outside", self.margin_outside)):
            margins.addWidget(QLabel(label)); margins.addWidget(control)
        form.addRow("Margins", margins)
        self.chapter_recto = QCheckBox("Start each chapter on a right-hand page (insert a blank page when needed)")
        self.chapter_recto.setChecked(True)
        form.addRow("Chapter starts", self.chapter_recto)
        layout.addWidget(note("This book setup is independent of Journal → Layout. A5 is 148 × 210 mm. "
                              "PDF chapters keep their original typography and are fitted inside these margins; "
                              "Word and ODT chapters are reformatted using the typography below."))
        layout.addLayout(form)

        typography = QFormLayout()
        self.body_font = ClickOnlyFontComboBox(); self.body_font.setEditable(True); self.body_font.setCurrentText("Liberation Serif")
        self.heading_font = ClickOnlyFontComboBox(); self.heading_font.setEditable(True); self.heading_font.setCurrentText("Liberation Sans")
        self.body_size = spin(11, 5, 40, 0.5, 1, " pt")
        self.heading_size = spin(16, 5, 48, 0.5, 1, " pt")
        self.title_size = spin(22, 8, 60, 0.5, 1, " pt")
        self.line_spacing = spin(14.5, 6, 60, 0.5, 1, " pt")
        self.paragraph_alignment = combo([("left", "Left"), ("center", "Centre"),
                                          ("right", "Right"), ("justify", "Justified (both sides)")], "justify")
        self.paragraph_space_after = spin(0, 0, 48, 0.5, 1, " pt")
        self.show_page_numbers = QCheckBox("Print book page numbers")
        self.show_page_numbers.setChecked(True)
        self.show_running_headers = QCheckBox("Print book title and chapter running headers")
        self.show_running_headers.setChecked(True)
        self.page_number_position = combo([("outside", "Outside corners"), ("center", "Centred")], "outside")
        typography.addRow("Body font", self.body_font)
        typography.addRow("Headings font", self.heading_font)
        typography.addRow("Body text size", self.body_size)
        typography.addRow("Heading size", self.heading_size)
        typography.addRow("Book title size", self.title_size)
        typography.addRow("Body line spacing", self.line_spacing)
        typography.addRow("Body paragraph alignment", self.paragraph_alignment)
        typography.addRow("Space after paragraphs", self.paragraph_space_after)
        typography.addRow(self.show_page_numbers)
        typography.addRow(self.show_running_headers)
        typography.addRow("Page number position", self.page_number_position)
        layout.addWidget(QLabel("<b>Book typography</b>"))
        layout.addLayout(typography)
        save = QPushButton("Save book layout and fonts")
        save.clicked.connect(self.save_book_layout)
        layout.addWidget(save, 0, Qt.AlignmentFlag.AlignRight)
        layout.addStretch(1)

    def _build_matter(self, parent: QWidget):
        layout = QVBoxLayout(parent)
        self.matter_tabs = QTabWidget()
        self.matter_fields = {}
        self.matter_save_status = {}
        for key, label in (("dedication", "Dedication"), ("epigraph", "Epigraph"),
                           ("foreword", "Foreword"), ("preface", "Preface"),
                           ("acknowledgements", "Acknowledgements"), ("introduction", "Introduction"),
                           ("appendices", "Appendices"), ("glossary", "Glossary"),
                           ("bibliography", "Consolidated bibliography"), ("index_note", "Index / index material")):
            page = QWidget()
            page_layout = QVBoxLayout(page)
            editor = QTextEdit()
            editor.setPlaceholderText(f"Enter the book's {label.lower()} here…")
            self.matter_fields[key] = editor
            page_layout.addWidget(editor, 1)
            footer = QHBoxLayout()
            status = QLabel("Saved")
            self.matter_save_status[key] = status
            editor.textChanged.connect(lambda section=key: self.matter_save_status[section].setText("Unsaved changes"))
            save = QPushButton(f"Save {label.lower()}")
            save.clicked.connect(lambda _checked=False, section=key: self.save_matter_section(section))
            footer.addWidget(status, 1)
            footer.addWidget(save)
            page_layout.addLayout(footer)
            self.matter_tabs.addTab(page, label)
        layout.addWidget(self.matter_tabs, 1)

    def _build_chapters(self, parent: QWidget):
        layout=QVBoxLayout(parent)
        self.chapter_table=ChapterDropTable(self.add_chapters, 0, 5); self.chapter_table.setHorizontalHeaderLabels(["Include", "Chapter title", "Authors", "Source file", "Chapter ID"])
        self.chapter_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.chapter_table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        self.chapter_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        buttons=QHBoxLayout(); add=QPushButton("Import chapter files…"); add.clicked.connect(lambda: self.add_chapters())
        remove=QPushButton("Remove selected chapter"); remove.clicked.connect(self.remove_chapter)
        up=QPushButton("Move up"); up.clicked.connect(lambda:self.move_chapter(-1)); down=QPushButton("Move down"); down.clicked.connect(lambda:self.move_chapter(1))
        save=QPushButton("Save chapter order"); save.clicked.connect(self.save_chapters)
        for b in (add,remove,up,down,save): buttons.addWidget(b)
        layout.addWidget(note("Import DOC, DOCX, ODT, RTF or PDF files, or drag them onto the chapter list. "
                              "Original submissions are copied unchanged into the book folder."))
        layout.addWidget(self.chapter_table,1); layout.addLayout(buttons)

    def choose_library(self):
        path=QFileDialog.getExistingDirectory(self,"Choose or create a book library")
        if path: self.set_library(Path(path))

    def set_library(self,path:Path):
        self.library=BookLibrary(path)
        self.settings.setValue("book_library",str(path))
        self.location.setText(f"Book library: {path}")
        self.refresh_books()

    def refresh_books(self, select=None):
        if not self.library: return
        self.books.blockSignals(True); self.books.clear()
        for folder in self.library.list_books(): self.books.addItem(folder.load().title or folder.path.name,str(folder.path))
        if select:
            i=self.books.findData(str(select.path)); self.books.setCurrentIndex(i)
        self.books.blockSignals(False); self.select_book(self.books.currentIndex())
        self._update_view()

    def new_book(self):
        if not self.library:
            self.choose_library()
            if not self.library:return
        dialog=NewBookDialog(self)
        if dialog.exec() and dialog.title.text().strip():
            folder=self.library.create_book(dialog.title.text().strip(),dialog.kind.currentData()); self.refresh_books(folder)

    def select_book(self,index):
        if not self.library or index<0:
            self.folder=None
            self.book_changed.emit("")
            self._update_view()
            return
        self.folder=BookFolder(self.library,Path(self.books.itemData(index)))
        self.load_book()
        self.book_changed.emit(self.folder.load().title)
        self.update_journal_logo_option()
        self._update_view()

    def load_book(self):
        if not self.folder:return
        book=self.folder.load()
        for key,field in self.fields.items(): field.setText(str(getattr(book,key)))
        self.year.setValue(book.publication_year); self.copyright_year.setValue(book.copyright_year)
        set_combo(self.page_size, book.trim_size)
        self.margin_top.setValue(book.margin_top_mm); self.margin_bottom.setValue(book.margin_bottom_mm)
        self.margin_inside.setValue(book.margin_inside_mm); self.margin_outside.setValue(book.margin_outside_mm)
        self.chapter_recto.setChecked(book.insert_blank_pages)
        self.body_font.setCurrentText(book.body_font); self.heading_font.setCurrentText(book.heading_font)
        self.body_size.setValue(book.body_font_size); self.heading_size.setValue(book.heading_font_size)
        self.title_size.setValue(book.title_font_size); self.line_spacing.setValue(book.line_spacing_pt)
        set_combo(self.paragraph_alignment, book.paragraph_alignment)
        self.paragraph_space_after.setValue(book.paragraph_space_after_pt)
        self.show_page_numbers.setChecked(book.show_page_numbers)
        self.show_running_headers.setChecked(book.show_running_headers)
        set_combo(self.page_number_position, book.page_number_position)
        source_label = "Journal logo" if book.logo_source == "journal" else "Custom logo"
        self.logo_label.setText(f"{source_label}: {book.logo_image}" if book.logo_image else "No logo selected")
        set_combo(self.logo_position, book.logo_position)
        for key, editor in self.matter_fields.items(): editor.setPlainText(getattr(book, key))
        for status in self.matter_save_status.values(): status.setText("Saved")
        self.contributors.setRowCount(0)
        for c in book.contributors:
            row=self.contributors.rowCount(); self.contributors.insertRow(row)
            for col,value in enumerate((c.name,c.role,c.affiliation,c.email,c.orcid)): self.contributors.setItem(row,col,QTableWidgetItem(value))
        self.chapter_table.setRowCount(0)
        for ch in book.chapters:
            row=self.chapter_table.rowCount(); self.chapter_table.insertRow(row)
            check=QTableWidgetItem(); check.setFlags(Qt.ItemFlag.ItemIsEnabled|Qt.ItemFlag.ItemIsUserCheckable); check.setCheckState(Qt.CheckState.Checked if ch.include else Qt.CheckState.Unchecked)
            self.chapter_table.setItem(row,0,check)
            for col,value in enumerate((ch.title,", ".join(ch.authors),ch.source_name,ch.id),1): self.chapter_table.setItem(row,col,QTableWidgetItem(value))
        self.status.setText(f"{len(book.chapters)} chapter(s)")

    def _update_view(self) -> None:
        has_book = self.folder is not None
        self.stack.setCurrentIndex(1 if has_book else 0)
        self.export_button.setEnabled(has_book)
        if not has_book:
            self.status.setText("No book open.")

    def save_details(self):
        if not self.folder:return
        book=self.folder.load()
        for key,field in self.fields.items(): setattr(book,key,field.text().strip())
        for key in ("isbn_print", "isbn_ebook"):
            value = getattr(book, key).strip()
            if value and not isbn13_valid(value):
                QMessageBox.warning(self, "Invalid ISBN", f"The {key.replace('_', ' ')} must be a valid 13-digit ISBN (check digit included).")
                return
        book.publication_year=self.year.value(); book.copyright_year=self.copyright_year.value()
        book.logo_position=self.logo_position.currentData()
        book.contributors=[]
        for row in range(self.contributors.rowCount()):
            vals=[self.contributors.item(row,col).text() if self.contributors.item(row,col) else "" for col in range(5)]
            if vals[0].strip(): book.contributors.append(Contributor(name=vals[0],role=vals[1] or "Author",affiliation=vals[2],email=vals[3],orcid=vals[4]))
        self.folder.save(book); self.books.setItemText(self.books.currentIndex(),book.title); info(self,"Book details","Book details saved.")

    def save_book_layout(self):
        if not self.folder:
            return
        width, height = trim_size_mm(self.page_size.currentData() or "A5")
        if (self.margin_inside.value() + self.margin_outside.value() >= width - 20 or
                self.margin_top.value() + self.margin_bottom.value() >= height - 20):
            QMessageBox.warning(self, "Margins too large", "The selected margins leave too little printable area for this book size.")
            return
        book = self.folder.load()
        book.trim_size = self.page_size.currentData() or "A5"
        book.margin_top_mm = self.margin_top.value()
        book.margin_bottom_mm = self.margin_bottom.value()
        book.margin_inside_mm = self.margin_inside.value()
        book.margin_outside_mm = self.margin_outside.value()
        book.insert_blank_pages = self.chapter_recto.isChecked()
        book.body_font = self.body_font.currentText().strip() or "Liberation Serif"
        book.heading_font = self.heading_font.currentText().strip() or "Liberation Sans"
        book.body_font_size = self.body_size.value()
        book.heading_font_size = self.heading_size.value()
        book.title_font_size = self.title_size.value()
        book.line_spacing_pt = self.line_spacing.value()
        book.paragraph_alignment = self.paragraph_alignment.currentData() or "justify"
        book.paragraph_space_after_pt = self.paragraph_space_after.value()
        book.show_page_numbers = self.show_page_numbers.isChecked()
        book.show_running_headers = self.show_running_headers.isChecked()
        book.page_number_position = self.page_number_position.currentData() or "outside"
        self.folder.save(book)
        info(self, "Book layout", "Book page size, margins, chapter starts and typography saved.")

    def choose_logo(self):
        if not self.folder:return
        file,_=QFileDialog.getOpenFileName(self,"Choose book logo","","Images (*.png *.jpg *.jpeg)")
        if not file:return
        self._save_logo(Path(file), "custom")

    def update_journal_logo_option(self, *_args):
        logo = None
        if self.state is not None and self.state.journal is not None:
            journal = self.state.journal.load_journal()
            logo = self.state.journal.logo_path(journal)
        available = logo is not None and logo.is_file()
        self.use_journal_logo_button.setEnabled(available and self.folder is not None)
        self.use_journal_logo_button.setToolTip(
            "Copy the current journal logo into this book's assets." if available
            else "Set a journal logo on the Journal screen first."
        )

    def use_journal_logo(self):
        if self.folder is None or self.state is None or self.state.journal is None:
            return
        journal = self.state.journal.load_journal()
        source = self.state.journal.logo_path(journal)
        if source is None or not source.is_file():
            info(self, "Journal logo unavailable", "Choose a journal logo before using it on this book.")
            return
        self._save_logo(source, "journal")

    def _save_logo(self, source: Path, kind: str):
        name = "cover_logo" + source.suffix.lower()
        assets = self.folder.path / "assets"
        assets.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, assets / name)
        book = self.folder.load()
        book.logo_image = name
        book.logo_source = kind
        self.folder.save(book)
        source_label = "Journal logo" if kind == "journal" else "Custom logo"
        self.logo_label.setText(f"{source_label}: {name}")

    def remove_logo(self):
        if not self.folder:return
        book=self.folder.load(); book.logo_image=""; book.logo_source="custom"; self.folder.save(book)
        self.logo_label.setText("No logo selected")

    def save_matter_section(self, key: str):
        if not self.folder or key not in self.matter_fields:
            return
        book = self.folder.load()
        setattr(book, key, self.matter_fields[key].toPlainText())
        self.folder.save(book)
        self.matter_save_status[key].setText("Saved")

    def add_chapters(self, files=None):
        if not self.folder:return
        if files is None:
            files,_=QFileDialog.getOpenFileNames(self,"Select chapter files","","Documents (*.doc *.docx *.odt *.rtf *.pdf)")
        if not files:return
        book=self.folder.load(); failures=[]
        for file in files:
            try:self.folder.add_chapter_file(Path(file),book)
            except Exception as exc:failures.append(f"{file}: {exc}")
        self.load_book()
        if failures:error(self,"Some chapters could not be imported","\n".join(failures))

    def save_chapters(self):
        if not self.folder:return
        book=self.folder.load(); by_id={ch.id:ch for ch in book.chapters}; ordered=[]
        for row in range(self.chapter_table.rowCount()):
            ident=self.chapter_table.item(row,4).text(); ch=by_id.get(ident)
            if ch:
                ch.title=self.chapter_table.item(row,1).text(); ch.authors=[x.strip() for x in self.chapter_table.item(row,2).text().split(",") if x.strip()]
                ch.include=self.chapter_table.item(row,0).checkState()==Qt.CheckState.Checked; ordered.append(ch)
        book.chapters=ordered; self.folder.save(book); self.status.setText("Chapter order saved.")

    def remove_chapter(self):
        row=self.chapter_table.currentRow()
        if row<0 or not self.folder:return
        id_item = self.chapter_table.item(row, 4)
        if id_item is None:
            return
        ident = id_item.text()
        book = self.folder.load()
        before = len(book.chapters)
        book.chapters = [chapter for chapter in book.chapters if chapter.id != ident]
        if len(book.chapters) == before:
            return
        self.folder.save(book)
        # Remove only this row. Rebuilding every chapter item on each click is
        # unnecessary and can stress Qt's item ownership when clearing a long list.
        self.chapter_table.removeRow(row)
        if self.chapter_table.rowCount():
            self.chapter_table.setCurrentCell(min(row, self.chapter_table.rowCount() - 1), 1)
        self.status.setText(f"{len(book.chapters)} chapter(s)")

    def move_chapter(self,step):
        row=self.chapter_table.currentRow(); target=row+step
        if row<0 or not 0<=target<self.chapter_table.rowCount():return
        items=[self.chapter_table.takeItem(row,col) for col in range(self.chapter_table.columnCount())]
        self.chapter_table.removeRow(row); self.chapter_table.insertRow(target)
        for col,item in enumerate(items):
            if item:self.chapter_table.setItem(target,col,item)
        self.chapter_table.setCurrentCell(target,1)

    def export(self):
        if not self.folder or (self.worker and self.worker.isRunning()):return
        self.save_chapters(); self.export_button.setEnabled(False); self.status.setText("Building book…")
        self.worker=Worker(lambda progress:export_book(self.folder,progress),self)
        self.worker.progress.connect(self.status.setText); self.worker.finished_ok.connect(self.export_done); self.worker.failed.connect(self.export_failed); self.worker.start()

    def export_done(self,path):
        self.export_button.setEnabled(True); self.status.setText(f"Created: {path}"); info(self,"Book exported",f"Book PDF created:\n{path}")

    def export_failed(self,message):
        self.export_button.setEnabled(True); self.status.setText("Export failed."); error(self,"Book export failed",message)

    def open_output(self):
        if self.folder:open_folder(self.folder.output)
