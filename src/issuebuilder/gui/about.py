"""About, release history and project credits."""

from PySide6.QtWidgets import QDialog, QTabWidget, QTextBrowser, QVBoxLayout

from .. import __version__


RELEASES = [
    ("0.14.3", "Fixes from a press test; covers and print files for books",
     "Glued covers keep their title over a picture and fill the bleed; long-edge flip for glued issues; Malayalam words on the spine; names such as ശ്രീജിത്ത് kept whole; PDF/A with Malayalam authors; books have a Cover and print tab, glue or staple print files, Malayalam front matter, end matter after the chapters and odd pages on the right."),
    ("0.14.2", "Fixes from a second production run",
     "Wide tables across both columns; Sanskrit (Devanagari) front matter, titles and language; Sanskrit in Submissions; Devanagari and Malayalam file names; Kerala name order in citations and metadata; Reviewed by and book review type; letters update the status; view-only buttons stay off and re-export needs export permission."),
    ("0.14.1", "Fixes from a production run",
     "Title page stays on one page with a logo; own publisher in the copyright line; old export files moved to output/_old_files; short tables kept on one page; Design table and caption choices saved at once; Cover and print fits smaller windows; picture-resolution warning only below 90 % of the target."),
    ("0.14.0", "Malayalam, English and Sanskrit; captions and tables; faster cover; spine designs",
     "Devanagari font included and other scripts removed; Sanskrit diacritics; ISSN optional until received, past issues re-exported with current details; suggested Malayalam wording for labels and months; bi-monthly frequency; figure and table captions kept with their objects; one table style; LibreOffice started once per session and cover-only preview updates; six spine designs with own colour and a live spine sketch; real cover on Cover and print."),
    ("0.13.2", "Fixes from a complete walk-through",
     "Review corrections no longer undone by the background preview; bold Malayalam headings; editorial board heading once; Malayalam honorifics and initials; Design panel no longer cut off; wider issue title; next-issue month suggested; one ISSN enough; backup name; Books chapter import; final export only without errors; staple and booklet messages; direct articles keep their manuscript in the register."),
    ("0.13.1", "Corrections kept in step, smoother flow between screens, final export",
     "Title and author corrections reach the Word working copy, the Review screen, the Issue screen and the submission record from wherever they are made; Open original as submitted; screens always show the latest values and ask before unsaved changes are lost; one place for each setting; Final export tick marks articles Published; new journals start with the Classic cover; complete cover options off for stapled issues; Malayalam labels table completed."),
    ("0.13.0", "First-run setup, logo colours and outline, six style sets, Malayalam labels, register in step",
     "Own user name and password at first start (no admin/admin), optional journal details; new lamp icon; logo without its white square, colour per place and contrast outline, logo on the back cover; back cover designs; six style sets with a complete-look preview; contents page styles; new issues keep the previous settings; paper GSM and type for the spine; complete cover on one sheet; journal and issue language with Malayalam headings typed by the journal; ISSN check and ISSN Portal button; every issue article in the submission register with details and status kept in step; real Layout preview; analyser and Submissions fixes."),
    ("0.12.0", "Users and roles, article first-page designs, six covers, spine settings, safer upgrades",
     "Users screen with Admin, Editor, Office staff, Viewer and own roles; five article first-page designs with tick boxes and How to cite in MLA/APA; small page logo; six cover designs and spine settings with a live preview; backup before a new version first opens a journal; backups keep working copies and exported PDFs; blind-copy, legacy-cover, landscape-table and rebuild fixes; Ghostscript in the Windows installer."),
    ("0.11.0", "Submissions, peer review, indexing files, backups, Malayalam headers",
     "Submission register with double-blind peer review, plagiarism and proof records and letters; Zenodo, DOAJ, CSV, RIS, BibTeX and JATS files with each export; automatic backups to a folder and a pen drive (50 kept); activity log for the admin; earlier versions of article details; Malayalam running headers and analyser rules; alt text, PDF language and PDF/A fallbacks; wide and landscape tables; statistics, author list and volume author index; fill details from DOI or ORCID."),
    ("0.10.0", "Complete journal templates, sign-in, APA/MLA references, cleaner screens",
     "Three complete templates (Humanities Classic, Contemporary Research, Two-column Research) with sample details, designed covers and a preview made by the real export; optional two-column text; 170 x 240 mm, 6 x 9 in and B5 page sizes; user sign-in with admin and recovery code; APA 7 or MLA 9 reference lists; simpler screens; Windows installer again; eleven bug fixes."),
    ("0.9.10", "Sidebar and contextual ribbon navigation",
     "Replaced the vertical workflow tabs with horizontal-text buttons in a left sidebar. Selecting a section updates the top ribbon with its available actions."),
    ("0.9.9", "Horizontal workflow navigation",
     "Moved the main workflow navigation and cover/template workspace selectors to horizontal tabs, and removed duplicate Cover and template menu shortcuts."),
    ("0.9.8", "Unified cover and template workspace",
     "Combined cover, template and print controls into one workspace with left-side navigation. Preset previews are available without opening a journal first, and the main workflow tabs now sit on the left."),
    ("0.9.6", "Editable journal cover presets",
     "Added five complete editable cover presets with palettes, title and logo placement, cover title fonts, alignment and tagline controls. Applied the selected cover template to live previews and generated cover exports."),
    ("0.9.5", "Editable Review block splitting and labels",
     "Lets editors split a merged PDF text block into separate parts and assign each part its own label, such as title, author, abstract or body. "
     "Adds line-by-line splitting for PDF-derived text and removes duplicate Review action controls."),
    ("0.9.4", "OCR page preservation and book chapter alignment fixes",
     "Preserves blank and mixed-size PDF pages during OCR reconstruction, force-OCRs sparse-text pages, and corrects book chapter margins and Arabic page numbers when blank pages are inserted."),
    ("0.9.3", "Template design and linked review previews",
     "Added a separate Template tab with live previews of journal page types and editable design, journal, issue and layout settings. "
     "Linked selected Review blocks to their page previews and refreshed previews after edits. Improved PDF text reconstruction "
     "to preserve continuous paragraphs and page reading order."),
    ("0.9.2", "Searchable PDF paragraph reconstruction",
     "Keeps loosely spaced source lines together as paragraphs during PDF extraction so text flows and justifies correctly after journal styling."),
    ("0.9.1", "Reference row saving and book alignment fix",
     "Added a save action to each reference row while keeping save-all. Preserved explicit paragraph justification "
     "for book text that follows a bold heading after a manual line break."),
    ("0.9.0", "Journal page designs and reference checking",
     "Added selectable journal page designs with editable cover and front-matter content. Added online reference lookup "
     "through Crossref and OpenAlex, Google Books for books, and editor-approved MLA 9 formatting. Fixed justification "
     "for book paragraphs that wrap beside floating pictures."),
    ("0.8.0", "Book chapter image and callout alignment",
     "Prevented stretched spacing beside floating pictures in book chapters. Preserved callout paragraph padding and alignment, "
     "kept rounded borders and QR images together when resizing, and scaled floating-object positions to the available page area."),
    ("0.7.3", "Word image scaling and paragraph layout fixes",
     "Scaled inline and floating Word images and text boxes in proportion to the source and output page sizes, "
     "preserving aspect ratios and margins. Preserved verse, short headings, lists, quiz choices and manually "
     "arranged text when applying book and journal paragraph alignment. Rebuilds cached journal layouts with these rules."),
    ("0.7.1", "Book pagination and Word layout refinements",
     "Scaled Word images and text boxes in proportion to page size and kept them within margins; added book and journal "
     "paragraph alignment and spacing controls while preserving verse, lists and short headings; added chapter page references, Roman-numbered front matter, "
     "Arabic chapter numbers and alternating book/chapter running heads, with controls for visibility and number placement; "
     "and ensured journal Contents pages show a footer number."),
    ("0.7.0", "Book page setup and typography",
     "Added book-specific trim sizes, margins, typography and right-hand chapter starts. Word and ODT chapters "
     "use the selected book style, PDF chapters are fitted within the selected page area, and front matter and "
     "chapters share one page size."),
    ("0.6.0", "Book workflow and publishing refinements",
     "Added drag-and-drop chapter importing; let each book use a copy of the active journal logo or a separate "
     "logo; changed front and back matter to full-page tabs with individual save actions; kept month and year "
     "together in one-line cover metadata; refined sparse-page OCR detection; and made repeated chapter removal "
     "remove only the selected table row."),
    ("0.5.0", "PDF text workflow and interface refinements",
     "Added per-PDF OCR, editable text/layout extraction and a separate issue-style stage while preserving the "
     "submitted PDF; made issue-wide fonts easier to find; added one-line journal and issue metadata cover settings; "
     "prevented mouse-wheel changes to numeric fields and closed dropdowns throughout the app; reorganized Export "
     "into a compact outputs strip and side-by-side Checks and Results panes; and made the article details dialog "
     "scroll within the available screen."),
    ("0.4.2", "Typography, OCR and export refinements",
     "Added issue-wide fonts and sizes for Word articles with per-script settings for bilingual issues; added "
     "optional OCR for scanned PDFs; made article opening-page headers journal-only and separated citations; "
     "kept top-corner cover logos within the top colour band; and made the Export checks and results panes "
     "resizable with easier-to-read messages."),
    ("0.4.1", "Issue archive, cover patterns and refinement",
     "Added a searchable past-issues archive with reopen and exported-PDF access; added 14 vector-inspired "
     "cover patterns and line-by-line cover detail placement; improved journal-logo selection and print defaults; "
     "prevented mouse-wheel changes to cover and print values; added header defaults; and made Review panes, "
     "table columns and page previews resizable."),
    ("0.4.0", "Cover design, page setup and live previews",
     "Added the selected journal logo to covers and book title pages with placement options; added line-by-line "
     "cover detail placement, more patterns and print defaults; added live front-cover and inside-page previews; "
     "added A3 page setup and "
     "A5-on-A4 / A4-on-A3 booklet choices; prevented dropdowns from changing on mouse-wheel scrolling; "
     "and added About, version history and project credits."),
    ("0.3.1", "Interface and workflow improvements",
     "Refined the journal, issue, review, layout, cover and export screens; improved dialogs, "
     "resizing, input guidance and error handling; strengthened the book publishing interface; "
     "and improved document conversion and system checks."),
    ("0.3.0", "Book publishing and multilingual workflow",
     "Added book projects, chapter management, front and back matter, ISBN validation, and book PDF export. "
     "Completed journal publishing and script-specific font mapping; improved PDF metadata and PDF/A diagnostics; "
     "and prepared Linux and Windows packaging."),
    ("0.1.2", "Windows conversion and diagnostics",
     "Made LibreOffice calls more reliable on Windows, added time limits, and improved self-test progress "
     "reporting."),
    ("0.1.1", "Packaged application reliability",
     "Fixed LibreOffice startup from the packaged application and added a self-test and unique output filenames."),
    ("0.1.0", "First complete application release",
     "Established the core journal workflow: project setup, manuscript import and analysis, page layout, "
     "issue assembly, electronic and print PDFs, covers, offprints, checks, the desktop interface and installers."),
]


class AboutDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("About Journal Issue Builder")
        self.resize(720, 520)
        tabs = QTabWidget()
        about = QTextBrowser()
        about.setHtml(
            f"<h2>Journal Issue Builder {__version__}</h2>"
            "<p>Offline desktop software for preparing journal issues and compiling books, "
            "including electronic PDFs, print files, covers and offprints.</p>"
            "<p>Licence: GNU Affero General Public License, version 3 (AGPL-3.0).</p>"
            "<p>Built with Python, Qt for Python (PySide6), LibreOffice, pikepdf, ReportLab, "
            "pdfplumber, pypdfium2 and python-docx. See the third-party notices for component licences.</p>"
        )
        history = QTextBrowser()
        history.setHtml("<h2>Version history</h2>" + "".join(
            f"<h3>Version {version} — {title}</h3><p>{summary}</p>"
            for version, title, summary in RELEASES
        ))
        credits = QTextBrowser()
        credits.setHtml(
            "<h2>Project credits</h2>"
            "<p><b>Dr. Shinoj PV</b><br>Assistant Professor of English and Controller of Examination<br>"
            "Kerala Kalamandalam</p>"
            "<p><b>Chief designer and software conceptualiser</b><br>Dr. Shinoj PV</p>"
            "<p><b>Conceptualisation, software vision, requirements, design, feature planning and overall "
            "implementation direction</b><br>Dr. Shinoj PV</p>"
            "<p><b>Coding and development tools</b><br>Codex, GitHub and Claude</p>"
            "<p>The product concept, workflow, design decisions and implementation direction are by "
            "Dr. Shinoj PV, who led the software from conception through implementation.</p>"
        )
        tabs.addTab(about, "About")
        tabs.addTab(history, "Version history")
        tabs.addTab(credits, "Credits")
        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
