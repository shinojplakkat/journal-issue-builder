"""0.14.2: fixes from a second production-style run (submissions to final export)."""

from issuebuilder.settings.models import Article, Author, Block


def test_kerala_names_are_cited_by_the_name_with_initials_after():
    from issuebuilder.citation import _initials, _surname_first
    from issuebuilder.outputs.metadata import split_name

    assert split_name("Shinoj P.V.") == ("P.V.", "Shinoj")
    assert split_name("Anil Kumar R.") == ("R.", "Anil Kumar")
    assert split_name("Dr. Meera Nair") == ("Meera", "Nair")
    assert split_name("डॉ. रामचन्द्र शर्मा") == ("रामचन्द्र", "शर्मा")
    assert _surname_first("Shinoj P.V.") == "Shinoj, P.V." and _initials("Shinoj P.V.") == "Shinoj, P. V."
    assert _initials("Phillip B. Zarrilli") == "Zarrilli, P. B."
    assert Article(authors=[Author(name="Anil Kumar R.")]).first_author_surname == "Kumar"


def test_file_names_keep_devanagari_and_malayalam_letters():
    from issuebuilder.settings.load_save import safe_name

    assert safe_name("शर्मा नाट्यशास्त्रे रसविचारः।") == "शर्मा_नाट्यशास्त्रे_रसविचारः"
    assert safe_name("പൗലോസ്") == "പൗലോസ്"


def test_devanagari_articles_are_sanskrit_in_the_metadata():
    from issuebuilder.outputs.metadata import iso2, language, language_name

    article = Article(title="नाट्यशास्त्रे रसविचारः", blocks=[Block(text="विभावानुभावव्यभिचारिसंयोगाद्रसनिष्पत्तिः")])
    assert language(article) == "san" and iso2("san") == "sa" and language_name(article) == "Sanskrit"


def test_sanskrit_front_matter_is_recognised():
    from issuebuilder.analyzer.blocks import split_names
    from issuebuilder.analyzer.rules import ABSTRACT_START, INSTITUTION_WORDS, KEYWORDS_START

    assert ABSTRACT_START.match("सारांशः: अस्मिन् लेखे")
    assert KEYWORDS_START.match("मुख्यशब्दाः: रसः, भावः")
    assert INSTITUTION_WORDS.search("संस्कृतविभागः, केरलकलामण्डलम्")
    assert split_names("Reviewed by Dr. Shinoj P.V.") == [("Shinoj P.V.", "")]
    assert split_names("डॉ. रामचन्द्र शर्मा") == [("रामचन्द्र शर्मा", "")]


def test_corrected_devanagari_name_keeps_one_honorific():
    from issuebuilder.article_sync import name_key

    assert name_key("डॉ. रामचन्द्र शर्मा") == name_key("रामचन्द्र शर्मा")


def test_book_reviews_and_editorials_are_recognised_by_title():
    from issuebuilder.analyzer.blocks import fill_details

    article = Article(blocks=[Block(text="Book Review: The Kathakali Complex", label="title"),
                              Block(text="Reviewed by Dr. Shinoj P.V.", label="author")])
    fill_details(article)
    assert article.type == "Book review" and article.authors[0].name == "Shinoj P.V."


def test_wide_tables_span_both_columns(tmp_path):
    from docx import Document
    from docx.oxml.ns import qn

    from issuebuilder.builder.word_layout import apply_columns, full_width_tables
    from issuebuilder.settings.models import LayoutSettings

    d = Document()
    for _ in range(3):
        d.add_paragraph("Body text " * 30)
    d.add_paragraph("Table 1: Tempo by kalam")
    d.add_table(rows=3, cols=8)
    d.add_paragraph("More text " * 30)
    layout = LayoutSettings.for_page_size("B5")
    layout.columns = 2
    apply_columns(d, layout)
    assert full_width_tables(d, layout) == 1
    sections = [s for s in d.element.body.iter(qn("w:sectPr"))]
    assert [s.find(qn("w:cols")).get(qn("w:num")) for s in sections] == ["2", "1", "2"]


def test_view_only_buttons_stay_off():
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QPushButton, QWidget

    from issuebuilder.gui.common import make_view_only

    QApplication.instance() or QApplication([])
    screen = QWidget()
    button = QPushButton("Re-export with current details…", screen)
    make_view_only(screen)
    button.setEnabled(True)               # a screen switching it on when a row is chosen
    assert not button.isEnabled()
