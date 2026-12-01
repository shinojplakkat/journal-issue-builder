from issuebuilder.importers import pdf_reader
from issuebuilder.pdfops.inspect import Line
from issuebuilder.importers.pdf_rebuild import extract_layout_pdf


def test_extracted_layout_preserves_empty_source_pages(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A5
    from docx import Document

    source = tmp_path / "sparse.pdf"
    canvas = Canvas(str(source), pagesize=A5)
    canvas.drawString(72, A5[1] - 72, "First page")
    canvas.showPage()
    canvas.showPage()  # an intentionally blank source page
    canvas.drawString(72, A5[1] - 72, "Third page")
    canvas.save()

    target = tmp_path / "extracted.docx"
    extract_layout_pdf(source, target)
    document = Document(target)
    # One section per source page preserves the blank middle page and avoids
    # flattening later pages to the first page's geometry.
    assert len(document.sections) == 3
    assert [p.text for p in document.paragraphs if p.text.strip()] == ["First page", "Third page"]


def test_unmapped_glyphs_only_suppress_affected_metadata(monkeypatch, tmp_path):
    monkeypatch.setattr(pdf_reader.pdf_inspect, "open_status", lambda _path: "ok")
    monkeypatch.setattr(pdf_reader.pdf_inspect, "page_count_and_size", lambda _path: (2, (148, 210)))
    monkeypatch.setattr(pdf_reader.pdf_inspect, "text_lines", lambda *_args, **_kwargs: [
        Line(page=0, text="A(cid:27) Malayalam title", size=22, top=20, x0=10, x1=200, bottom=30),
        Line(page=0, text="Author Name", size=12, top=40, x0=10, x1=200, bottom=50),
    ])

    report = pdf_reader.check_pdf(tmp_path / "encoding-problem.pdf")

    assert report.ok
    assert report.suggestions["title"] == ""
    assert report.suggestions["authors"] == ["Author Name"]
    assert report.warnings == [
        "Some PDF pages have no text layer (pages 2); OCR is recommended.",
        "Some PDF text has an unreadable character mapping. Check the suggested title, authors and abstract.",
    ]


def test_unmapped_glyphs_in_body_keep_clean_metadata_suggestions(monkeypatch, tmp_path):
    monkeypatch.setattr(pdf_reader.pdf_inspect, "open_status", lambda _path: "ok")
    monkeypatch.setattr(pdf_reader.pdf_inspect, "page_count_and_size", lambda _path: (2, (148, 210)))
    monkeypatch.setattr(pdf_reader.pdf_inspect, "text_lines", lambda *_args, **_kwargs: [
        Line(page=0, text="A Clear Article Title", size=22, top=20, x0=10, x1=200, bottom=30),
        Line(page=0, text="Author Name", size=12, top=40, x0=10, x1=200, bottom=50),
        Line(page=1, text="Body with (cid:27) unreadable glyph", size=10, top=40,
             x0=10, x1=200, bottom=50),
    ])

    report = pdf_reader.check_pdf(tmp_path / "body-encoding-problem.pdf")

    assert report.suggestions["title"] == "A Clear Article Title"
    assert report.suggestions["authors"] == ["Author Name"]
    assert report.warnings
