# Journal Issue Builder

Offline desktop program (Windows and Ubuntu) that assembles a journal issue from submitted
articles in DOC, DOCX, ODT and PDF: an electronic issue PDF, per-article PDFs, print files for
stapled (saddle-stitch) or glued binding, covers with spine, and single-article offprints.

Version: 0.9.10. Licence: AGPL-3.0. See [CHANGELOG.md](CHANGELOG.md) for release notes and [BLUEPRINT.md](BLUEPRINT.md) for the
module status, implementation choices, and outstanding sample/printer validation.

## Requirements

- LibreOffice (installed separately) — converts DOC/ODT and lays out Word articles.
- Optional: Ghostscript — grayscale print interiors.
- Fonts: Liberation Serif/Sans by default. Layout lets you add a local OTF/TTF/TTC font and map it
  to a writing system; Manjari Malayalam is included in the Linux installer.

The installers contain Python, Qt and all Python libraries.

## How it works

1. **Import** (`importers/`): the submitted file is copied into the issue folder (originals are never
   changed). DOC/ODT are converted to DOCX with LibreOffice; tracked changes are accepted and
   comments removed in a working copy. PDFs are checked (password, damage, scans) and their title,
   authors and abstract are suggested from font sizes.
2. **Analysis** (`analyzer/`): every paragraph of a Word article gets a label (title, author, ORCID,
   institution, abstract, keywords, headings, body, references, …) with a confidence score. Rules
   live in `analyzer/rules.py`. ORCID iDs are checksum-validated.
3. **Review** (GUI): the editor corrects labels; corrections are saved in `article.json`.
4. **Article layout** (`builder/word_layout.py`): a copy of the author's Word file is changed —
   page size, mirrored margins, journal fonts and sizes per label, images and tables fitted to the
   text width — and LibreOffice makes the PDF. Tables, footnotes and images are kept. Scripts: Latin (English,
   romanised Sanskrit with IAST / ISO 15919 diacritics), Malayalam and Devanagari.
   "Author's style" changes only page size and margins. PDF articles are inserted unchanged (scaled
   to the page size if needed, with a warning when body text would fall below 9 pt).
5. **Assembly** (`assembler/`): front matter (title page, imprint, editorial board, contents),
   articles and optional back matter, with blank-page balancing (each part starts on a set side),
   roman/arabic numbering and a contents page iterated until its page count is stable.
6. **Outputs** (`outputs/`, `cover/`, `pdfops/`):
   - electronic issue: page labels matching printed numbers, bookmarks, clickable contents, DOI,
     journal website and email links, metadata, and an optional proof watermark; blank pages removed by default;
   - per-article PDFs cut from the issue, so page numbers match;
   - print interior: glue mode in page order (even count), staple mode imposed two-up on A4 (A5
     journal) or A3 (A4 journal) in booklet order (multiple of 4); gutter shift; per-paper duplex,
     flip-edge and colour/grayscale profiles;
   - covers: staple fold sheet; glue wrap (back | spine | front) with bleed, crop and fold marks on
     A3, spine = sheets × paper thickness + glue allowance (or a measured stack);
   - calibration sheets (100 mm rulers, unprintable edge, duplex flip arrows);
   - offprints with cover, publication details and editorial board, "how to cite", original page
     numbers and side.
7. **Checks** (`checks/validation.py`): missing journal/issue/article data, ISSN and ORCID check
   digits, DOI suffix warnings, duplicate articles across issues, abstract length, small scaled text,
   low-resolution article and cover images, missing cover files and missing script fonts. Export
   reports fonts that are not embedded.
   Every export writes `output/export_log.txt`.

Page numbers, running headers and the first-page citation line are drawn with ReportLab and laid
over the pages with pikepdf, so they look the same on Word-built and PDF articles. Review supports
editing, merging and splitting Word blocks; corrections are recorded in each article's JSON file.
Inside-front and inside-back pages can carry journal notes or advertisements.
The review screen can look up references in Crossref and Google Books, use OpenAlex when Crossref has no close match,
show candidate metadata, and apply editor-approved MLA 9
Works Cited formatting. Unmatched items remain unchanged unless the editor edits them; online lookup requires internet access.

The layout editor prevents mouse-wheel changes to point sizes and dropdowns, includes live page previews
and a saved-defaults action. Cover settings include logo placement, additional patterns, and a live front-cover preview;
the main window fits the available screen, remains resizable, and has explicit minimize, maximize
and restore controls.
Journal settings include five selectable page design systems, editable journal-level cover and front-matter text,
and custom primary/accent colours. The selected design is reflected in generated covers and in title, imprint,
editorial board and contents pages; the layout preview includes front and back covers.

## Templates, sign-in and references (0.10)

- `settings/templates.py` defines three complete templates (Humanities Classic, Contemporary Research,
  Two-column Research): palette, page size, typography, margins, headers, columns, cover style and sample
  journal details. `apply_template()` applies the design and, unless details are kept, the sample details.
- `cover/styles.py` draws the template covers: shapes and pictures with ReportLab, text boxes as small Word
  pages rendered by LibreOffice (Unicode-safe); text that overflows its box is reported.
- `preview.py` builds the Design-screen preview with the real export code on a temporary copy of the journal
  and issue (the issue's first articles, or `sample_articles.py` when it has none).
- Two-column text: `builder/word_layout.apply_columns()` closes a one-column section after the title block and
  sets the rest of the article in a continuous two-column section.
- `auth.py`: per-computer accounts (`users.json` in the user's application-data folder), PBKDF2 password
  hashes, one-time admin recovery code (from 0.13 the first account is created in a first-run setup).
- `references.py`: MLA 9 and APA 7 formatting, offline reading of references with no online record (marked
  "Please check"), and detection of in-text citations in the other style. The style is set per journal.

## Editorial work, indexing files and safety (0.11)

- `editorial.py`: submission register and reviewer list (`editorial/register.json`), received versions, the
  double-blind copy (`blind_copy()` removes identity paragraphs found by the analyser and replaces author names),
  review requests with due dates, plagiarism and proof records. There are no reviewer accounts.
- `letters.py`: letters and the certificate of publication as DOCX on the journal letterhead, PDF by LibreOffice.
- `outputs/metadata.py`: per-article Zenodo upload sets (`metadata.json` in the Zenodo deposition shape), DOAJ
  article XML, CSV list, RIS, BibTeX and JATS 1.3 XML; written to `output/publishing/` by each export. No network.
- `safety.py`: zipped backups of the journal folder without `work/` and `output/` (on close, before export, on
  demand), kept in a backup folder and a pen-drive folder (newest 50 by default; copies made while the pen drive
  is absent are queued). Settings in `backup.json` next to `users.json`. Restore unpacks into an empty folder.
  `activity_log.jsonl` in the journal folder (admin-only viewer). Article history: each changed save of
  `article.json` keeps the previous version in `articles/<id>/history/` (30 kept).
- `pdfops/shaped.py`: running headers and citation lines that the bundled Latin fonts cannot draw (Malayalam)
  are set on small pages of one Word file by LibreOffice, cropped and placed on the page; cached per session.
- `analyzer/rules.py`: Malayalam markers for abstract, keywords and references, Malayalam names and institutions.
- `settings/script_fonts.ensure_bundled_fonts()`: installs the bundled Manjari and Noto Serif Devanagari fonts for the current user at start-up
  when no Manjari font is installed.
- Accessibility: picture descriptions (`Article.alt_texts`) written to `wp:docPr/@descr`; `/Lang` and
  `DisplayDocTitle` in the PDFs. PDF/A: built-in `PDFA_def.ps` and a Pillow-generated sRGB profile when
  Ghostscript or the system has none; article PDFs get PDF/A copies too.
- Wide tables: six or more columns are set smaller; with `Article.landscape_tables`, seven or more columns go in a
  landscape section, and `pdfops/merge.assemble()` turns landscape pages onto the portrait page.
- `statistics.py`: figures from issues and the register, author database (keyed by ORCID, else folded name),
  volume author index (DOCX). `lookup.py`: Crossref / DataCite by DOI and the public ORCID record, on request.

## Users, article first page, covers and upgrades (0.12)

- `auth.py`: users carry a role; `BUILT_IN_ROLES` (Admin, Editor, Office staff, Viewer) and own roles (`roles` in
  `users.json`) map each area in `AREAS` to `none`, `view` or `edit`. Users files from 0.10/0.11 (no role) read
  as Admin for the admin account and Editor for the others. `gui/common.make_view_only()` makes a screen read-only;
  screens with no access are not built.
- `builder/word_layout.first_page()`: five first-page designs (`LayoutSettings.first_page_design`), authors below
  the title or in a borderless two-column table (`authors_placement`), `show_*` switches, and the "How to cite"
  block from `citation.py` (MLA 9 / APA 7). Page numbers are known only after layout, so `make_plan` lays out the
  articles whose pages changed a second time when citations are on.
- `pdfops/stamp.py`: the small page logo (`page_logo_*`), kept clear of the running head and the page number.
- `cover/styles.py`: six designs, `JournalSettings.cover_parts` switches; `cover/wrap.spine_pdf()` builds the spine
  (colour, logo, text typeset by LibreOffice and turned to read top-down); `preview.py` adds a back-spine-front
  view. Old ("legacy") covers pick a readable text colour and shrink long text before cutting it.
- `safety.check_program_version()`: `JournalSettings.saved_with_version`; backup before the first use by a new
  version; warning for journals saved by a newer version. `tests/data/journal_0_9_10` is a journal written by
  0.9.10, opened and exported by `tests/test_v012.py`.
- The Windows build copies Ghostscript (`gswin64c.exe`, `gsdll64.dll`) into the program's `bin` folder.

## Data on disk

```
<Journal folder>/
  journal.json
  assets/                      logo
  issues/vol1-issue2/
    issue.json                 issue details, layout, print, cover and export settings
    assets/                    cover pictures
    originals/                 copies of the submitted files
    work/                      converted and laid-out files (can be deleted; rebuilt as needed)
    articles/<id>/article.json labels, details, review status
    output/                    PDFs and export_log.txt; publishing/ (Zenodo, DOAJ, CSV, RIS, BibTeX, JATS)
  editorial/register.json      submissions and reviewers; editorial/<MS number>/ files, reports, letters
  activity_log.jsonl           who did what, when
  backups/                     default backup folder (zip files)
```

## Book publishing (new)

The **Book Publishing** tab provides a separate workflow for edited volumes and authored monographs.
It stores books independently from journal issues, so existing journal data and workflows are not changed.

- Create a book library and individual book projects.
- Record title, subtitle, publisher, publication place/year, edition, language, subject, print/digital ISBN,
  copyright details, trim size and series information.
- Maintain editor, author and contributor records (affiliation, email, ORCID and biography fields in the data model).
- Import multiple DOC, DOCX, ODT, RTF and PDF chapter files. Submitted originals are copied unchanged.
- Edit chapter titles and author bylines, reorder chapters, and choose which chapters to include.
- Add dedication, epigraph, foreword, preface, acknowledgements, introduction, appendices, glossary,
  consolidated bibliography and index material.
- Generate a single PDF with title page, publication-details page, contents, contributor list, optional
  front/back matter, and the selected chapters in the saved order.
- Validate ISBN-13 check digits before saving book details. ISBNs are recorded, not assigned by the app;
  publishers must obtain them through the relevant ISBN agency.

The first implementation deliberately focuses on compiling edited volumes from supplied chapter files.
Chapter source formatting is retained rather than re-typeset. Printer-specific cover wraps/spine calculations,
full print-imposition controls, automated index generation, EPUB output, detailed page-numbering schemes,
and automatic chapter-reference consolidation are not yet included. The book workflow is separate from
journal publishing and does not alter existing journal folders.

## Development

```
python -m pip install -e ".[dev]"
python -m pytest                     # unit, pipeline (needs LibreOffice) and window tests
python -m issuebuilder doctor        # checks LibreOffice, Ghostscript and the libraries
python -m issuebuilder               # opens the program window
python samples/make_samples.py out/  # invented sample articles (DOCX, ODT, PDF, Malayalam)
```

## Building the installers

The workflow `.github/workflows/build.yml` runs tests and package install checks on Windows and
Ubuntu for pull requests targeting `main`. Versioned pushes to `main` (or a manual Actions run)
also publish the Windows installer and Ubuntu package as a GitHub release tagged `v<version>`.

## Implementation choices and limits

- pikepdf, ReportLab, pdfplumber and pypdfium2 are used instead of PyMuPDF. LibreOffice lays out
  articles instead of the planned Pandoc and Typst pipeline. The implementation edits a copy of the
  author's Word file, preserving more existing document structure.
- Low-level PDF editing is handled in `pdfops/`; cover and output modules call its shared helpers.
- An optional PDF/A-2b copy can be made with Ghostscript when its PDF/A definition file and an sRGB
  ICC profile are installed. Run veraPDF on that output before relying on conformance.
- Export reports fonts that are not embedded. Generated overlays and front matter use embedded
  fonts; fonts inherited from submitted PDFs may still be missing.
- The repository has generated sample manuscripts but not the 10–20 real, anonymised manuscripts
  or printed calibration/binding results required by the blueprint's acceptance criteria.

See THIRD_PARTY_NOTICES.md for the components and their licences.

## Logo, style sets, language and the register (0.13)

- `auth.py` (users file format 2): no default account; `create_first_admin()` makes the owner (cannot be removed
  or demoted). Format-1 files have their users cleared once (roles kept). `gui/login.SetupDialog` is the first-run
  setup; `apply_setup_details()` writes the optional journal details.
- `appicon.py` draws the program icon; `packaging/make_icon.py` writes the PNG and ICO from it.
- `logo.py`: `remove_background()` (near-white flood fill from the edges), `recolour()` (darkness becomes the
  colour's strength), `add_outline()` (ring outside the silhouette), `prepare()` cached in the temp folder;
  `for_place()` applies `JournalSettings.logo_colours` / `logo_outline`. `cover/styles.prepare_logos()` samples the
  background under the logo to choose the automatic colour.
- `cover/styles.BACK_DESIGNS`, `back_cover()`, `BACK_LOGO_POSITIONS`.
- `settings/templates.py`: six templates, each with a `look` (first-page design, author placement, contents style,
  back design, back logo, spine colours, outline); with "keep details" they act as style sets and keep the editor's
  `show_*`, citation and page-logo choices.
- `settings/load_save.create_issue()` copies the latest issue's layout, printing, export and cover settings and
  cover pictures (`_carry_over`); the spine text and measured stack are not copied.
- `builder/front_matter.CONTENTS_STYLES` (`LayoutSettings.contents_style`).
- `cover/spine.paper_caliper_mm()` / `cover_caliper_mm()` (µm per gsm by paper type); `cover/wrap.physical()`,
  `journal_thickness()`, `COVER_SHEETS`, `cover_sheet()`; `ExportSettings.complete_cover`, `cover_sheet`.
- `settings/labels.py`: English labels, `JournalSettings.labels_ml`, `IssueSettings.language` /
  `resolved_language`; `label()`, `issue_line()`, `article_labels()` used by the front matter, covers, spine and
  the article first page. `settings/issn.py`: check digit, `issn_line()`, `portal_url()`, `address_problem()`.
- `preview.py`: `build_preview(layout=…, all_parts=True)` renders every page part with unsaved layout settings
  (Layout screen); a "Complete look" image combines the cover spread with the article and contents pages.
- `editorial_sync.py`: one submission record per issue article, linked by `Submission.issue_folder` and
  `article_id`; `sync_issue()`, `article_saved()`, `submission_saved()`, `mark_published()` (called by
  `run_export` when the proof watermark is off). New status `In issue`.
- `tests/test_v013.py` covers the above.

## Corrections in step and screen flow (0.13.1)

- `article_sync.py`: `details_to_blocks()` writes corrected title, subtitle and author names into the labelled
  blocks (author names replaced in place, markers kept; extra names appended, removed ones cut out);
  `blocks_to_details()` copies them back, keeping each author's ORCID, e-mail and affiliation by position;
  `differ()`. Edited blocks reach only the working copy through `word_layout.apply_reviewed_blocks`; files in
  `originals/` are never written. Called from the Issue and Review details windows, Review edit/split/merge,
  Submissions "Add to current issue" and `editorial_sync.submission_saved()`.
- `gui/common.form_state()`, `mark_clean()`, `has_unsaved()`: a screen's entry values are compared with those
  after loading or saving; `MainWindow.confirm_leave()` asks Save / Discard / Stay on tab change, issue change
  and close. Widgets with the `untracked` property (viewers, calculators) are ignored. Screens reload on show.
- `ExportSettings.final_export`: `run_export` calls `mark_published()` only when it is set and the proof
  watermark is off; `create_issue` resets it for the next issue.
- `JournalFolder.create()` writes `cover_style="classic"`; journals without the key stay `legacy`.
- `settings/labels.LABELS`: `author_index`, `publisher`, `contact`, `peer_review`, `copyright`, `licence` added;
  `abstract`, `keywords`, `pages` removed.
- `tests/test_v0131.py` covers the above; `tests/test_gui.py` checks that no screen looks changed right after
  loading.

## 0.13.2 notes

- `IssueFolder.update_article(article_id, **fields)` changes only the given fields of the stored article; used by
  background work (`builder.article.build_articles` page counts, `assembler.issue.make_plan` page numbers) so a
  correction saved meanwhile is kept.
- `article_sync.name_key()` compares author names without honorifics, dots and spacing.
- `tests/test_v0132.py`.

## 0.14.0 notes

- `settings/script_fonts.SCRIPT_RANGES`: Devanagari (incl. Vedic extensions) and Malayalam only; other text is
  Latin. `fonts/NotoSerifDevanagari-*.ttf` (OFL) is bundled, installed per user and by the .deb. The Liberation
  fonts cover IAST / ISO 15919 letters and combining marks (`tests/test_v0132.py`).
- `JournalSettings.issn_known`: set when an ISSN is saved; `checks.validation` warns about a missing ISSN only
  after that. `gui/screens/past_issues.reexport()` runs `run_export(force=True)` for the selected issue,
  replacing its PDFs.
- `settings/labels.ML_DEFAULTS` and `malayalam(key, journal)`: a key missing from `labels_ml` uses the default; an
  empty string prints English. The Journal screen saves every key.
- `settings/models.months_between_issues()` reads the frequency with non-letters removed ("Bi-monthly").
- `builder/word_layout.style_tables()` (before `restyle`) and `style_captions()` (after): `LayoutSettings.table_style`
  (`shaded`, `lines`, `grid`, `keep`), `LayoutSettings.style_captions`. Captions are recognised by `CAPTION_RE`
  (English, Malayalam, Devanagari words); keepNext ties a caption to its picture or table, header rows repeat
  (`w:tblHeader`).
- `tools/libreoffice.convert()` reuses one profile per session under a lock; a concurrent or failed call uses a
  fresh temporary profile.
- `preview.build_preview()` is serialised (`_BUSY`); `_interior_fingerprint()` ignores cover/spine settings and the
  issue's cover assets, so a cover-only change remakes only the covers in the kept copy (`_covers_only`).
- `cover/wrap.spine_style()`, `spine_shapes()`, `spine_margins()`, `SPINE_STYLE_NAMES`; `JournalSettings.spine_style`
  (`match` or a cover style). `gui/screens/design.spine_sketch()` draws the spine from the screen's values.
- Cover and print shows the cover picture from the Design preview cache (`work/_preview/cache`).
- `gui/common.Worker.wait_all()` is called before the window closes.
- `tests/test_v0140.py`.

## 0.14.1 notes

- `settings/models.copyright_statement()` puts `publisher` in place of the sample publisher name.
- `builder/front_matter.title_page()` takes the logo's height out of the gap above the publisher.
- `outputs/export._set_aside_old_outputs()` moves files of the outputs being remade to `output/_old_files`.
- `builder/word_layout.style_tables()` keeps tables of up to 15 rows together (cantSplit + keepNext).
- `tests/test_v0141.py`.

## 0.14.2 notes

- `builder/word_layout.full_width_tables()`: in layouts with two or more columns, top-level tables with
  `FULL_WIDTH_TABLE_COLUMNS` (4) or more columns, with an adjacent caption, are put in a one-column continuous
  section.
- `settings/names.given_and_surname()`: trailing initials are the given part; used by `citation`,
  `outputs/metadata.split_name` and `statistics.index_name/sort_name`.
- `outputs/metadata.language()` returns `san` for Devanagari text; `language_name()`, `iso2()` map it.
- `analyzer/rules.py`: `SA_ABSTRACT`, `SA_KEYWORDS`, `SA_REFERENCES`, Devanagari institution words;
  `NO_CAPITALS_TEXT` for name lines.
- `gui/common.lock_off()`: view-only buttons stay disabled (event filter on EnabledChange).
- `tests/test_v0142.py`.

## 0.14.3 notes

- `cover/wrap.glue_cover()`: covers at exact page size over stretched copies of the text-free cover
  (`CoverPages.front_base`, `back_base`) for the bleed; `_separate_sheet()` and `_crop_marks()` for separate pages.
- `pdfops/compose.Layer.stretch`; `compose_sheet()` opens each source once.
- `outputs/printing.flip_edge_for()` (glue: long edge, staple: short edge) unless `PrintSettings.flip_choice` is
  set; `profile_key()` maps B5, 6x9 and 170x240 to the `other` paper profile.
- `settings/names.without_indic_title()`: a Malayalam or Devanagari title counts only when a full stop or a space
  follows it.
- `tools/ghostscript.make_pdfa2b()` takes non-ASCII document details out before the conversion and puts author,
  subject and keywords back into the metadata.
- `books/matter.py`: front and end matter as Word pages through LibreOffice, with English and Malayalam `LABELS`.
- `books/press.py`: `as_journal()` lets a book use the journal's cover, spine and print code; `press_files()`,
  `cover_preview()`, `thickness()`.
- `books/export.export_book_files()` returns `BookResult(pdf, files, notes)`; `_sequence()` places the parts and
  counts blank pages.
- `gui/screens/books.keep_typed()` saves typed values before a chapter import, a change of book and closing.
- `gui/common.Worker.start()` does nothing when its window is closed (`MainWindow.closed`).
- `tests/test_v0143.py`.
