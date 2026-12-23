"""0.14.1: fixes from a production-style run of 0.14.0."""

from types import SimpleNamespace

from issuebuilder.settings.models import JournalSettings, copyright_statement


def test_copyright_names_the_journals_own_publisher():
    j = JournalSettings(publisher="Kerala Kalamandalam")
    assert "Sample" not in copyright_statement(j) and "Kerala Kalamandalam" in copyright_statement(j)
    j.copyright_text = "© 2027 Kalamandalam. All rights reserved."
    assert copyright_statement(j) == "© 2027 Kalamandalam. All rights reserved."


def test_title_page_with_a_tall_logo_stays_on_one_page(tmp_path):
    from PIL import Image
    import pikepdf

    from issuebuilder.builder.front_matter import title_page
    from issuebuilder.settings.models import IssueSettings, LayoutSettings
    from issuebuilder.tools import libreoffice

    logo = tmp_path / "logo.png"
    Image.new("RGB", (300, 420), "navy").save(logo)
    layout = LayoutSettings.for_page_size("A5")
    j = JournalSettings(title="Kalamandalam Journal of Performing Arts", publisher="Kerala Kalamandalam",
                        address="Vallathol Nagar, Cheruthuruthy, Thrissur 679531", website="www.kalamandalam.ac.in")
    issue = IssueSettings(volume=1, number=1, month="January", year=2027, title="Special Issue: Costume and Gesture")
    docx = title_page(j, issue, layout, logo).save(tmp_path / "title.docx")
    pdf = libreoffice.convert([docx], "pdf", tmp_path)[docx]
    with pikepdf.open(pdf) as doc:
        assert len(doc.pages) == 1


def test_previous_export_files_are_set_aside(tmp_path):
    from issuebuilder.outputs.export import OLD_FILES_DIR, _set_aside_old_outputs

    out = tmp_path / "output"
    (out / "print").mkdir(parents=True)
    (out / "articles").mkdir()
    staple = out / "print" / "v1_print_interior_staple_A5-booklet-on-A4_24pages.pdf"
    staple.write_bytes(b"%PDF")
    (out / "articles" / "a.pdf").write_bytes(b"%PDF")
    (out / "notes.txt").write_text("mine")
    options = SimpleNamespace(electronic_issue=True, electronic_articles=True, publishing_files=False,
                              print_interior=True, print_cover=False)
    assert _set_aside_old_outputs(out, options, "v1") == 2
    assert not staple.exists() and (out / OLD_FILES_DIR / "print" / staple.name).is_file()
    assert (out / "notes.txt").is_file()                    # the person's own files are left alone


def test_short_tables_stay_on_one_page():
    from docx import Document
    from docx.oxml.ns import qn

    from issuebuilder.builder.word_layout import style_tables
    from issuebuilder.settings.models import LayoutSettings

    d = Document()
    t = d.add_table(rows=5, cols=2)
    style_tables(d, LayoutSettings.for_page_size("A5"))
    rows = t._tbl.findall(qn("w:tr"))
    assert all(p.pPr is not None and p.pPr.find(qn("w:keepNext")) is not None
               for row in rows[:-1] for p in row.iter(qn("w:p")))
