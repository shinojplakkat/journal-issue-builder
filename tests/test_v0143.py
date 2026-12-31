"""0.14.3: fixes from a press test (journal issues and books, every size, binding, spine and cover)."""

import io
import re

import pikepdf
import pytest
from docx import Document
from PIL import Image

from issuebuilder.books.export import _sequence, export_book_files
from issuebuilder.books.matter import Part
from issuebuilder.books.models import Chapter, Contributor
from issuebuilder.books.storage import BookLibrary
from issuebuilder.settings.models import Article, Author, IssueSettings, JournalSettings
from issuebuilder.tools.ghostscript import GHOSTSCRIPT
from issuebuilder.tools.libreoffice import LIBREOFFICE

needs_office = pytest.mark.skipif(LIBREOFFICE.find() is None, reason="LibreOffice is not installed")
needs_gs = pytest.mark.skipif(GHOSTSCRIPT.find() is None, reason="Ghostscript is not installed")
MM = 72 / 25.4


def _picture(path, page=0, width=600):
    import pypdfium2

    pdf = pypdfium2.PdfDocument(str(path))
    try:
        sheet = pdf[page]
        return sheet.render(scale=width / sheet.get_width()).to_pil().convert("RGB")
    finally:
        pdf.close()


def _text(path, page):
    import pdfplumber

    with pdfplumber.open(path) as pdf:
        return pdf.pages[page].extract_text() or ""


def _ink(path, page):
    """Share of the page that is not white."""
    grey = _picture(path, page, 300).convert("L")
    dark = sum(grey.histogram()[:200])
    return dark / (grey.width * grey.height)


# ---- names -----------------------------------------------------------------------------------

def test_names_that_begin_like_a_title_are_kept_whole():
    from issuebuilder.analyzer.blocks import split_names
    from issuebuilder.article_sync import name_key
    from issuebuilder.settings.names import given_and_surname

    assert split_names("ശ്രീജിത്ത് വി.") == [("ശ്രീജിത്ത് വി.", "")]
    assert given_and_surname("ശ്രീജിത്ത് വി.") == ("ശ്രീജിത്ത്", "വി.")
    assert split_names("श्रीनिवास शर्मा") == [("श्रीनिवास शर्मा", "")]
    assert split_names("ശ്രീ ജയൻ കെ.") == [("ജയൻ കെ.", "")]
    assert split_names("പ്രൊഫ. ഡോ. രാജൻ") == [("രാജൻ", "")]
    assert name_key("ഡോ.സുധ എം.") == name_key("സുധ എം.")
    assert Article(authors=[Author(name="ശ്രീധരൻ")]).first_author_surname


def test_offprint_citation_uses_the_name_not_the_initials():
    from types import SimpleNamespace

    from issuebuilder.outputs.offprint import how_to_cite

    article = Article(title="Sound and Silence", authors=[Author(name="Shinoj P.V.")])
    text = how_to_cite(JournalSettings(title="KJPA"), IssueSettings(volume="3", number="2", year=2026),
                       SimpleNamespace(article=article, pages_label="1–9"))
    assert text.startswith("Shinoj, P. V. (2026).")


# ---- printing --------------------------------------------------------------------------------

def test_glued_pages_flip_on_the_long_edge_and_booklets_on_the_short_edge():
    from issuebuilder.outputs.printing import flip_edge_for, profile_key

    printing = IssueSettings().printing
    for paper in ("A5", "A4", "A3", "B5", "6x9", "170x240"):
        assert flip_edge_for("glue", printing, paper) == "long"
        assert flip_edge_for("staple", printing, paper) == "short"
    printing.flip_choice = True
    printing.paper_profiles["A4"] = {"flip_edge": "short"}
    assert flip_edge_for("glue", printing, "A4") == "short"
    assert profile_key(printing, "B5") == profile_key(printing, "6x9") == "other"


def test_malayalam_issue_has_malayalam_words_on_the_spine():
    from issuebuilder.cover.wrap import spine_text

    journal = JournalSettings(title="കലാപഠനം", language="ml")
    text = spine_text(journal, IssueSettings(volume="3", number="2", year=2026, language="ml"))
    assert "വാല്യം 3" in text and "ലക്കം 2" in text and "Vol." not in text


# ---- journal cover ---------------------------------------------------------------------------

def _journal(tmp_path, picture=True, size="A5"):
    from issuebuilder.settings.load_save import JournalFolder
    from issuebuilder.settings.models import LayoutSettings

    journal = JournalFolder.create(tmp_path / "journal")
    js = journal.load_journal()
    js.title, js.cover_style = "Kalamandalam Studies", "classic"
    journal.save_journal(js)
    folder = journal.create_issue(3, 2, "November", 2026)
    issue = folder.load()
    issue.layout = LayoutSettings.for_page_size(size)
    issue.printing.binding_mode = "glue"
    if picture:
        Image.new("RGB", (1200, 1700), (200, 30, 30)).save(folder.assets / "front.jpg")
        issue.cover.front_image = "front.jpg"
    folder.save(issue)
    return journal, folder


@needs_office
def test_glued_cover_with_a_picture_keeps_its_title_and_fills_the_bleed(tmp_path):
    from issuebuilder.cover.wrap import cover_pages, glue_cover

    journal, folder = _journal(tmp_path)
    js, issue = journal.load_journal(), folder.load()
    covers = cover_pages(journal, folder, js, issue)
    out = tmp_path / "print"
    out.mkdir()
    files, _notes, wrap = glue_cover(covers, js, issue, 120, out, "issue")
    assert "Kalamandalam" in _text(files[0], 0)
    with pikepdf.open(files[0]) as pdf:
        box = [float(v) for v in pdf.pages[0].mediabox]
    sheet_w, sheet_h = box[2] / MM, box[3] / MM
    picture = _picture(files[0], 0, 1600)
    scale = picture.width / sheet_w
    right = (sheet_w + wrap.width_mm) / 2 - 1               # 1 mm inside the bleed edge
    top, bottom = (sheet_h - wrap.height_mm) / 2 + 1, (sheet_h + wrap.height_mm) / 2 - 1
    front_middle = (sheet_w + wrap.spine_mm + wrap.page_width_mm) / 2
    # The title band is seen, not hidden behind the picture.
    left = (sheet_w + wrap.spine_mm) / 2 + 5
    band = picture.crop((int(left * scale), int((top + 5) * scale), int((right - 8) * scale), int((top + 60) * scale)))
    pixels = [band.getpixel((x, y)) for x in range(0, band.width, 4) for y in range(0, band.height, 4)]
    assert sum(1 for r, g, b in pixels if not (r > 150 and g < 80 and b < 80)) > len(pixels) / 3
    assert not (out / "_spine").exists()
    for x, y in ((right, sheet_h / 2), (front_middle, top), (front_middle, bottom)):
        assert min(picture.getpixel((int(x * scale), int(y * scale)))) < 200, (x, y)


@needs_office
def test_cover_preview_is_not_squeezed_by_a_thin_spine(tmp_path):
    from issuebuilder.cover.wrap import cover_pages
    from issuebuilder.preview import _spread

    journal, folder = _journal(tmp_path, picture=False, size="A3")
    covers = cover_pages(journal, folder, journal.load_journal(), folder.load())
    picture = Image.open(io.BytesIO(_spread(journal, folder.load(), covers, 38, tmp_path / "w", 900)))
    assert abs(picture.height / picture.width - 420 / (2 * 297 + 3)) < 0.03


# ---- PDF/A -----------------------------------------------------------------------------------

@needs_gs
def test_pdfa_keeps_malayalam_authors(tmp_path):
    from issuebuilder.tools.ghostscript import make_pdfa2b

    source, target = tmp_path / "a.pdf", tmp_path / "b.pdf"
    with pikepdf.new() as pdf:
        pdf.add_blank_page(page_size=(420, 595))
        pdf.docinfo["/Author"] = "സുധ എം.; Meera Nair"
        pdf.docinfo["/Subject"] = "Studies, pp. 1–9"
        pdf.save(source)
    done, message = make_pdfa2b(source, target, title="കലാപഠനം")
    if not done and ("ICC" in message or "PDFA_def" in message):
        pytest.skip(message)
    assert done, message
    with pikepdf.open(target) as pdf:
        assert "സുധ എം." in str(pdf.docinfo["/Author"])
        assert "1–9" in str(pdf.docinfo["/Subject"])


# ---- books -----------------------------------------------------------------------------------

def _book(tmp_path, language="English"):
    malayalam = language == "Malayalam"
    folder = BookLibrary(tmp_path / "books").create_book("കേരളീയ കല" if malayalam else "The Living Archive", "edited")
    word = "കലാപഠനം " if malayalam else "performance "
    for number in (1, 2):
        source = tmp_path / f"c{number}.docx"
        document = Document()
        for _ in range(3):
            document.add_paragraph(word * 40)
        document.save(source)
        folder.add_chapter_file(source, folder.load())
    book = folder.load()
    book.language, book.trim_size = language, "A5"
    if malayalam:
        book.body_font = book.heading_font = "Manjari"
    book.contributors = [Contributor("സുധ എം." if malayalam else "Lakshmi Varma", "Editor", "Kalamandalam")]
    book.preface = word * 20
    book.bibliography = word * 10
    for chapter, title in zip(book.chapters, ("അടവുകൾ", "വിദൂഷകൻ") if malayalam else ("Memory", "Silence")):
        chapter.title = title
    folder.save(book)
    return folder


def test_end_matter_follows_the_chapters_and_odd_pages_are_on_the_right(tmp_path):
    front = [(Part("title", "Title", None, True), tmp_path, 1), (Part("contents", "Contents", None, True), tmp_path, 2)]
    chapters = [(Chapter(id="one", title="One"), tmp_path, 3), (Chapter(id="two", title="Two"), tmp_path, 2)]
    back = [(Part("bibliography", "Bibliography", None, True), tmp_path, 1)]
    runs = _sequence(front, chapters, back, True)
    order = [run.kind for run in runs if run.kind != "blank"]
    assert order == ["front", "front", "chapter", "chapter", "back"]
    page = 1
    for run in runs:
        assert run.first == page
        if run.kind != "blank":
            assert run.first % 2 == 1
        page += run.count


@needs_office
@pytest.mark.parametrize("language", ["English", "Malayalam"])
def test_book_glue_bound_has_all_its_pages_cover_and_print_files(tmp_path, language):
    folder = _book(tmp_path, language)
    book = folder.load()
    book.binding = "glue"
    folder.save(book)
    result = export_book_files(folder)
    names = [f.name for f in result.files]
    assert any("interior_glue" in n for n in names) and any("cover_glue" in n for n in names)
    if language == "Malayalam":
        assert "കേരളീയ" in result.pdf.name
    interior = next(f for f in result.files if "interior_glue" in f.name)
    with pikepdf.open(interior) as pdf:
        assert len(pdf.pages) % 2 == 0
        assert round(float(pdf.pages[0].mediabox[2]) / MM) == 148
    assert _ink(interior, 0) > 0.002                  # the title page is printed, in either language
    with pikepdf.open(result.pdf) as pdf:
        with pdf.open_outline() as outline:
            titles = [item.title for item in outline.root]
        assert titles.index(book.chapters[0].title) < titles.index(book.chapters[1].title) < len(titles) - 1


@needs_office
def test_book_stapled_is_imposed_as_a_booklet(tmp_path):
    folder = _book(tmp_path)
    book = folder.load()
    book.binding = "staple"
    folder.save(book)
    result = export_book_files(folder)
    interior = next(f for f in result.files if "interior_staple" in f.name)
    pages = int(re.search(r"(\d+)pages", interior.name).group(1))
    with pikepdf.open(interior) as pdf:
        assert pages % 4 == 0 and len(pdf.pages) == pages // 2
        assert round(float(pdf.pages[0].mediabox[2]) / MM) == 297
    assert any("cover_staple" in f.name for f in result.files)


def test_typed_book_details_are_kept_when_a_chapter_is_imported(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets")
    from PySide6.QtCore import QSettings

    from issuebuilder.gui.screens.books import BooksScreen

    app = widgets.QApplication.instance() or widgets.QApplication([])
    folder = BookLibrary(tmp_path / "books").create_book("Typed Book", "edited")
    screen = BooksScreen(QSettings(str(tmp_path / "s.ini"), QSettings.Format.IniFormat))
    screen.set_library(tmp_path / "books")
    app.processEvents()
    screen.fields["publisher"].setText("Kerala Kalamandalam")
    screen.keep_typed()
    assert folder.load().publisher == "Kerala Kalamandalam"
    screen.deleteLater()


def test_no_job_starts_in_a_closed_window(monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    widgets = pytest.importorskip("PySide6.QtWidgets")
    from issuebuilder.gui.common import Worker

    app = widgets.QApplication.instance() or widgets.QApplication([])
    window = widgets.QMainWindow()
    screen = widgets.QWidget()
    window.setCentralWidget(screen)
    ran = []
    window.closed = True
    Worker(lambda progress: ran.append(1), screen).start()
    Worker.wait_all()
    assert not ran
    window.closed = False
    Worker(lambda progress: ran.append(1), screen).start()
    Worker.wait_all()
    app.processEvents()
    assert ran == [1]
