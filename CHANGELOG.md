# Changelog

## 0.14.3

Fixes from a press test: journal issues and books in English and Malayalam, in A5, 6 × 9 in, 170 × 240 mm, B5,
A4 and A3, stapled and glued, with every cover design, with and without cover pictures.

Journal issues

- Glued cover with a cover picture: the title, issue line, logo and ISSN are printed again (only the picture
  was printed).
- Glued issues: the duplex instruction is now long-edge flip for every page size (all sizes except A5 said short
  edge, which prints the backs upside down). Cover and print has "Flip: automatic".
- The cover colour and picture reach the full bleed on all sides, also at the head and foot.
- Front, back and spine given as separate pages have bleed and trim marks.
- Malayalam issues: വാല്യം and ലക്കം on the spine instead of "Vol." and "No."; cover titles are bold.
- Malayalam and Devanagari names that begin like a title keep their first letters (ശ്രീജിത്ത്, ശ്രീധരൻ, श्रीनिवास).
- PDF/A copies are made for issues and articles with Malayalam or Sanskrit author names, and for offprints.
- Colour or black and white can be chosen for B5, 6 × 9 in and 170 × 240 mm inside pages.
- A glued A3 issue gets a test sheet for the inside pages as well as for the cover.
- Offprints cite "Shinoj, P. V.", as the rest of the issue does.
- The cover picture on Cover and print is no longer squeezed when the spine is thin.
- Contemporary cover: the text at the foot no longer touches the edge of its block.
- Closing the program while a preview is about to be made no longer ends it with an error.

Books

- New Cover and print tab: six cover designs, colours, pictures, back-cover text, spine, paper and binding, with
  a picture of the finished cover.
- Files for printing: inside pages for glue binding or as a stapled booklet, cover with spine, bleed and trim
  marks, and test sheets. The reading PDF includes the covers.
- Malayalam books: title page, dedication, preface, contents and running heads are printed (they were blank).
- Appendices, bibliography, index and contributors come after the chapters (they were before chapter 1).
- Odd page numbers are always on right-hand pages; blank pages are counted.
- Inner and outer margins are right on every page, also in the front matter.
- Malayalam titles are kept in the file name.
- Details that were typed but not saved are kept when chapters are imported or another book is opened, and
  Build book PDF uses them.
- Book sizes 5.5 × 8.5 in, 5 × 8 in, 170 × 240 mm and A3 can be printed.

## 0.14.2

Fixes from a second production-style run: submissions with two reviewers, reports, letters, a revised
version and acceptance; English, Sanskrit (Devanagari) and Malayalam articles with figures, wide tables and
references; a book review; two-column B5 and one-column A4 layouts; offprints, statistics, publishing files,
users with limited roles, backup and restore, final export.

- Wide tables in two-column pages are set across the whole page width with their caption, instead of
  being squeezed into one column.
- Sanskrit articles in Devanagari: abstract (सारांशः), keywords (मुख्यशब्दाः), references (ग्रन्थसूची) and
  affiliations (विभागः, विश्वविद्यालयः …) are recognised; डॉ., प्रो., श्री are treated as titles, so a
  corrected name no longer prints "डॉ. डॉ."; the article is marked Sanskrit (sa) in the PDF, register,
  statistics and publishing files.
- Submissions: Sanskrit can be chosen as the language.
- File names keep Devanagari vowel signs and Malayalam chandrakkala (they were dropped).
- Names written with initials after them ("Shinoj P.V.", "Anil Kumar R.") are cited and listed as
  "Shinoj, P. V." and "Anil Kumar, R." (citations, RIS, BibTeX, JATS, DOAJ, author index) and file names use the
  name, not the initial.
- "Reviewed by" before a reviewer's name is not part of the name; titles beginning "Book Review" or
  "Editorial" set the article type.
- A revision letter sets the status to Revision requested, a revised version to Revised and an acceptance
  letter to Accepted.
- People who may only look at a screen can no longer use buttons that the screen switched on again after a
  row was chosen (for example Re-export, Edit title and authors, Check references); re-exporting a past issue
  needs permission to export.

## 0.14.1

Fixes from running 0.14.0 as a journal office would (new journal, English, Sanskrit and Malayalam articles
with pictures and tables, a mixed and a Malayalam issue, final export, ISSN added later, re-export).

- The title page no longer spills onto a second, almost empty page when the journal has a logo.
- The copyright line names the journal's own publisher instead of "Sample Publisher".
- An export moves the files of the previous export into output/_old_files, so files from earlier settings
  (for example a stapled print file after changing to glue binding) no longer sit next to the new ones.
- Tables of up to 15 rows are kept on one page.
- The Tables and Captions choices on the Design screen are saved as soon as they are changed.
- Cover and print fits a 1280-pixel-wide window without a sideways scroll bar.
- Pictures a few dpi under the print target no longer raise a warning (warning below 90 % of the target).

## 0.14.0

- Scripts: English, Malayalam and Sanskrit only. Sanskrit can be in Devanagari (Noto Serif Devanagari is now
  included and installed) or in roman letters with diacritics (ā ī ū ṛ ṝ ḷ ṃ ḥ ṅ ñ ṭ ḍ ṇ ś ṣ …). The other
  scripts were removed from the settings and the checks.
- ISSN: an issue without an ISSN is accepted without a message and the ISSN line stays empty. Once an ISSN has
  been entered, later issues are checked for it.
- Past issues: "Re-export with current details…" makes an earlier issue again with the journal details as they
  are now (for example a newly received ISSN); its old PDFs are replaced.
- Malayalam wording for every heading, label and month is suggested and can be corrected on the Journal screen;
  a line left empty prints in English. "Restore suggested Malayalam wording" puts the suggestions back.
- The next-issue month suggestion understands "Bi-monthly", "Half-yearly" and similar spellings.
- Captions of pictures and tables ("Figure 1", "Fig. 2", "Table 3", "Chart", "Plate", ചിത്രം, പട്ടിക, चित्र,
  सारणी …) are recognised, centred with the label in bold, and kept on the same page as their picture or
  table.
- Tables get one look for the whole issue (Design screen → Tables): shaded header row with thin lines, rules
  only, or a full grid; the header row repeats when a table runs onto the next page. "As submitted" keeps
  them unchanged.
- Faster previews: LibreOffice starts once per session instead of every time, and a change to the cover or
  spine remakes only the covers.
- Spine: six spine designs matching the cover styles (by default the spine follows the cover), its own colour
  with a button to return to the design's colour, and a sketch on the Design screen that changes as you type,
  showing the spine's thickness, logo, title, volume and issue, and year.
- Cover and print shows the real cover as the export makes it, instead of the old drawing.
- Closing the program while a preview is being made no longer ends with an error.

## 0.13.2

Fixes found by working through the whole program as a user (first run, English, Malayalam and mixed issues,
Submissions, Review, Design, Layout, Cover and print, Export, Offprints, Books, Users, File menu)
- A correction made on the Review screen could be undone a few seconds later by the article preview that was
  still being made in the background; background work now changes only the page count or page numbers of the
  article as it is stored at that moment.
- Malayalam text in the headings of the generated pages (Contents, Editorial Board, Volume/Issue line) was not
  bold.
- Editorial board page: the heading "Editorial Board" no longer appears twice; the list under the
  Editor-in-Chief is headed "Members" (a new line in the Malayalam labels table).
- Malayalam author names: "ഡോ." and similar honorifics are left out like "Dr.", and the full stop after initials
  (പി.വി.) is kept; a name written with or without an honorific is no longer taken as a correction (this caused
  "പി.വി.." with two full stops).
- "Address:" written before an address is left out of the affiliation.
- Design screen: the style pictures and several settings were cut off at the right; long choices now fit the
  panel. Shorter names on the preview buttons.
- Issue screen: the issue title box was too narrow to read.
- New issue: the suggested month and year follow the previous issue and the journal's frequency.
- A journal with only a print ISSN (or only an online one) is no longer reported as an error.
- The style's sample cover picture is named as such in the checks instead of a resolution warning.
- File > Back up now made a backup named "…_False.zip"; it is named "…_manual.zip" again.
- Books: "Import chapter files…" did nothing.
- Final export: the checks run first, and a final export is not made while they show errors.
- Cover and print: for stapled issues the calculation no longer speaks of a spine and a complete cover sheet.
- Layout: only the booklet arrangement that suits the page size can be chosen.
- Layout: the language-font setting starts on Malayalam instead of Arabic.
- An article added directly on the Issue screen keeps its manuscript file with its submission record.

## 0.13.1

Corrections kept in step
- A correction of the title, subtitle or author names made on the Issue screen, in Submissions or in the
  details window is written into the working copy of the Word file too, so the Review screen and the printed
  article page show it. A paragraph corrected on the Review screen ("Edit / split selected…", "Merge") updates
  the Issue screen and the submission record. Author markers, ORCID iDs, e-mails and affiliations are kept.
- The author's file as submitted is never changed; "Open original as submitted" on the Review screen opens it.
- "Update article details from labels" asks before it replaces details corrected by hand.

Smoother flow between screens
- Every screen shows the latest saved values when it is opened, so screens no longer undo each other's changes
  (Design and Layout could, before).
- Leaving the Journal, Issue, Layout or Cover and print screen (or closing the program) with unsaved changes asks:
  Save, Discard changes, or Stay here.
- One place for each setting: page size and the body and headings fonts, cover design, spine (including an own
  spine text), logo colour and outline, How to cite and the citation line on the Design screen; margins, sizes,
  headers, language fonts and page parts on Layout; paper, binding, thickness, the sheet for the complete cover and
  cover pictures on Cover and print; the journal logo file on the Journal screen. Changing the page size on Design
  also sets type sizes and margins suited to it.
- Cover and print shows the settings of the older (pre-0.10) cover only for journals that still use it.
- The OFFPRINT band is chosen on the Offprints screen only.
- Removed: "Defaults for new issues" on the Journal screen (new issues copy the previous issue), and the option to
  apply a style set with its sample journal details.

Fixes
- Exports marked the articles Published every time the PROOF watermark was off; now only an export with the new
  "Final export (published version)" tick does, after a question.
- A new journal started with the pre-0.10 cover while the Design screen showed "Classic"; new journals now start
  with the Classic cover, and the Design screen marks a style set only when one was really chosen.
- For stapled issues the "Complete cover" tick and the cover sheet choice are switched off (stapled covers always
  print back and front on one A4 or A3 sheet).
- Malayalam labels table: removed the Abstract, Keywords and Pages lines (they had no effect); added Author Index
  and the imprint headings Publisher, Contact, Peer review, Copyright and Licence.
- Current cover designs always use the journal logo (an old per-issue copy could be out of date).

## 0.13.0

First run
- No default admin/admin any more: on first start a setup asks for your own user name and password; the first
  account is the Admin (owner) and gets a one-time recovery code. Sign-ins made by earlier test versions are
  cleared once. The setup can also take the journal's details (title, ISSNs, publisher, editors, board, logo) or
  be skipped, and offers to keep the current journal folder or start a new empty journal.
- New program icon: a Kerala lamp (nilavilakku) over an open book.

Logo
- The white square around the logo is removed automatically, so the logo keeps its own shape.
- Logo colour for each place (front cover, back cover, spine, inside pages): original, automatic (white on dark,
  black on light), black, white, red, yellow or any colour.
- A thin contrast outline (white on dark, black on light) wherever the logo appears, with an on/off tick.
- The logo can go on the back cover (bottom centre, left or right) with the address.

Design
- Six style sets (Humanities Classic, Contemporary Research, Two-column Research, Quiet Minimal, Kerala Heritage,
  Photographic). Clicking one shows the complete look in the preview (back cover, spine, front cover, article and
  contents pages); everything can then be adjusted. A style changes only the look, never the journal's details or
  what is shown on the pages.
- Back cover designs chosen separately from the front.
- Contents page styles: dots, page number at the right, page number first, thin line, title then page number.
- A new issue keeps the previous issue's layout, style, printing, export and cover choices.

Printing
- Paper GSM and type (ordinary, chemical-free/acid-free, art paper) and cover card GSM work out the journal's
  thickness and the spine width; a measured thickness still takes precedence.
- Complete cover: back, spine and front on one sheet for any binding; sheet automatic (A3, else SRA3), A3, SRA3,
  13 × 19 in or exact size.

Language and journal details
- Journal language (English, Malayalam, bilingual) and issue language (automatic, all English, all Malayalam,
  mixed). The fixed headings and labels can be typed in Malayalam on the Journal screen; an empty line prints in
  English; a mixed issue shows headings in both languages.
- ISSN check-digit check, labels p-ISSN/e-ISSN (or Print/Online ISSN), and a "Check on ISSN Portal" button that
  opens the record in the browser. Web and e-mail addresses are checked (for example ".ac.an").

Submissions and issues kept in step
- Every article in an issue has a submission record, also when it was added directly on the Issue screen.
- Title, authors, e-mail and type corrected on either screen are copied to the other; "Add to current issue" uses
  the details typed in Submissions.
- The status follows the article: "In issue", "Published" with the date after a final export, back to "Accepted"
  when removed from the issue.

Fixes
- Layout screen: the page preview is now made by the real export, for every page part, and follows changes
  (the old sketch did not change for Article page and Contents, and ran header words together).
- Issue list shows the full title (title: subtitle); line breaks inside titles become spaces.
- Analyser: postal addresses ("Address: …", PIN codes) are no longer read as author names.
- Submissions: the empty gap under "Number" on the Details tab.
- Quiet Minimal cover: the title no longer runs into the logo.

## 0.12.0

Your data across versions
- The first time a new version opens a journal it makes a backup first; a journal saved by a newer version opens
  with a warning (saving it in the older version could lose the newer settings).
- Every build now opens a journal made by version 0.9.10 and checks that its issue and articles are intact.
- Backups now also keep each article's working copy (the 0.11 backups left them out) and the exported PDFs of the
  issues, but not the print-shop files; a missing working copy is made again from the original file.
- Automatic backups are skipped when nothing has changed; Backup settings shows the space used.

Users and roles
- New Users screen (admin): the users and their roles; add, reset, remove; change the password.
- Roles Admin, Editor, Office staff and Viewer, and roles of your own; for each part of the program a role has no
  access, view only, or view and change. Screens a role may only view are read-only.

Article first page
- Five designs (classic, modern, boxed, ruled, compact); authors and affiliations below the title or in a column
  at the left of the abstract; tick boxes for affiliations, ORCID, e-mail, dates, DOI, abstract and keywords.
- "How to cite this article" in MLA 9 and/or APA 7 with the article's page numbers.
- A very small journal logo on every page and/or each article's first page: ten positions, 2.5 to 15 mm.

Covers and spine
- Six cover designs (classic, contemporary, research, minimal, heritage, full photograph), each with tick boxes for
  what the front and back show, and a title colour.
- Spine settings: full or short title or none, volume and issue, year, logo, spine and text colours. The spine is
  typeset by LibreOffice, so Malayalam titles print; long spine texts are set smaller to fit.
- The Design screen saves every change at once and updates the real preview by itself; a new "Whole cover with
  spine" view shows back, spine and front together.

Fixes
- Blind copies for reviewers: author names split across Word's text pieces, and names in headers, footers,
  footnotes and text boxes are now removed.
- Covers of journals made before 0.10: unreadable white text on a light back cover, and front text cut off.
- Wide tables on landscape pages were shrunk instead of turned.
- Articles were not laid out again after changing their details, picture descriptions or the landscape setting.
- Ghostscript is included in the Windows installer (PDF/A, grayscale and smaller files work without installing it).
- Smaller: the restore check, "ഡോ." in author matching, a Word-cleaning warning.

## 0.11.0

Submissions and double-blind peer review
- New Submissions screen: manuscript register (numbers MS-YYYY-NNN), received and revised versions, status and
  decision dates, English or Malayalam articles.
- Reviewer list; send a manuscript to a reviewer with a due date; overdue reviews shown in red; record each report
  (recommendation, comments, report file). No reviewer logins: the office sends the files.
- Blind copy for reviewers: author, affiliation, ORCID and e-mail lines removed, author names replaced by "[Author]",
  document properties cleared.
- Plagiarism-check record (tool, date, similarity, report) and author-proof record (sent, returned, corrections).
- Letters on the journal letterhead as Word and PDF: acknowledgement, request to review, revision request,
  acceptance, decision (not accepted), proof letter and certificate of publication (Malayalam names print correctly).
- "Add to current issue" imports the accepted manuscript with its received and accepted dates.

Publishing and indexing files (offline, made with each export)
- Zenodo upload set per article (PDF + metadata.json + instructions) for DOIs through Zenodo; type the DOI back in the
  article details.
- DOAJ article XML, article list (CSV), RIS and BibTeX citations, JATS XML per article.
- Article page numbers are kept in the article files after export.

Safety
- Automatic backups (zip of the journal folder) when the program closes and before every export, into the backup
  folder and a pen-drive folder; the newest 50 copies are kept. When the pen drive is not plugged in the backup is
  kept in the folder and copied to the pen drive next time. File > Back up now, Backup settings, Restore a backup
  (into a new folder; the open journal is never overwritten).
- Activity log (who did what, when), File > Activity log, for the admin only.
- Earlier versions of article details: every save keeps the previous version (30 kept); restore from the article
  details window.

Malayalam and English articles
- Running headers and first-page citation lines in Malayalam are typeset by LibreOffice (previously left out).
- The analyser recognises Malayalam abstract, keywords and references headings, Malayalam author names and
  institutions.
- The bundled Manjari font is installed for the user automatically when missing.
- File names keep Malayalam letters intact.

Accessibility and archiving
- Picture descriptions (alt text) in the article details; written into the article; a check lists pictures without one.
- PDFs carry the document language (English or Malayalam) and show the title in the window bar.
- PDF/A: works without Ghostscript's PDFA_def.ps or a system sRGB profile (built-in fallbacks); PDF/A copies of the
  article PDFs too.

Difficult articles
- Tables with many columns are set in smaller type; optionally very wide tables go on turned (landscape) pages.

Statistics and authors
- New Statistics screen: issues, articles, pages, languages, submissions, acceptance rate, days to decision and to
  publication, review turnaround, overdue reviews; saved as CSV.
- Author list from all published issues (ORCID-aware), saved as CSV; volume author index as a Word file.
- Article details: fill empty details from a DOI (Crossref or DataCite/Zenodo) and an author from the ORCID record
  when online; add an earlier author with their saved details.

## 0.10.0

Templates
- Three complete journal templates: Humanities Classic (6 x 9 in, single column, picture cover with title band,
  contents on the back cover), Contemporary Research (170 x 240 mm, typographic cover, shaded abstract) and
  Two-column Research (A4, two-column text, contents on the front cover).
- Choosing a template sets fonts, sizes, margins, headers, colours, cover and back cover; it can also fill in the
  template's sample journal details, logo and cover picture ("Keep my journal details" changes the design only).
- New Design screen with a preview made by the real export (covers, title page, contents, article pages).
- Optional two-column body text; title-block alignment; abstract styles; heading colour now applies to articles.
- New page sizes: 170 x 240 mm, 6 x 9 in and B5; stapled booklets of these sizes are centred on A3 with trim marks.

Sign-in
- User accounts for the computer: first sign-in as admin / admin, forced password change, one-time recovery code;
  the admin adds, resets and removes users (File > Users).

References
- Journal reference style: APA 7 or MLA 9 (Design screen). References without an online record are formatted from
  their own text and marked "Please check"; in-text citations in the other style are listed for correction.
- MLA: full stop after the author names.

Interface
- Removed the top "ribbon" that repeated every button; removed the Window menu; one flat list of screens (Design,
  Layout and Cover and print are no longer nested); Layout has three tabs instead of six; the approximate cover
  preview was replaced by the Design screen's real preview; no doubled row numbers in the article list; the export
  progress bar appears only while exporting; no duplicate "New book" button.
- Cover tagline and back-cover text are edited on the Journal screen.

Fixes
- Export no longer crashes when a booklet print arrangement does not match the page size (and the log is written).
- Changing an issue's volume or number renames its folder and refuses a number already in use.
- The first-page citation line no longer prints over the running header.
- The cover title colour setting is used; the dark reading band is drawn only over cover photographs.
- Cover text that does not fit is reported instead of being cut silently.
- Making PDFs no longer needs Qt.
- Print notes report the colour mode actually produced; calibration sheets only for the papers in use.
- Ubuntu package recommends OCRmyPDF and Tesseract; the Windows installer is built again.

## 0.9.10

- Replaced the vertical workflow tabs with a left sidebar of horizontal-text buttons and a contextual top ribbon.
- The ribbon now shows actions available for the selected screen.

## 0.9.9

- Moved the main workflow navigation and cover/template workspace selectors to horizontal tabs.
- Removed duplicate Cover and template menu shortcuts.

## 0.9.8

- Combined cover, template and print controls into one workspace with left-side navigation.
- Added preset previews that work without opening a journal first.
- Moved the main workflow tabs to the left side of the application.

## 0.9.7

- Added integrated cover and template controls, live cover-image preview, typography colors, and millimetre-based logo positioning.

## 0.9.6

- Added five complete editable journal cover presets with palette, title placement, logo placement, cover font, alignment and tagline controls.
- Applied cover template settings to generated cover exports and the live Template preview.

## 0.9.5

- Added per-part labels when editing or splitting Review blocks, so merged PDF text can be separated into title, author, abstract and body rows.
- Added an option to split every non-empty line while editing PDF-derived text, and removed duplicate Review action controls.

## 0.9.4

- Preserve blank and mixed-size PDF pages during OCR reconstruction, force OCR for sparse-text pages, and retain accurate page geometry.
- Correct book chapter inside/outside margins and Arabic page numbering when chapters are assembled with inserted blank pages.

## 0.9.3

- Added a separate Template tab with a live preview of journal covers, front matter, article pages and other issue pages, plus editable journal, issue and layout settings.
- Highlight the selected Review block in the page preview, scroll to its page, and refresh the preview after block edits.
- Improve PDF-to-Word paragraph reconstruction by grouping ordinary line spacing, restoring page reading order and removing footer page numbers.

## 0.9.2

- Keep loosely spaced lines from searchable PDFs together as paragraphs during extraction, preserving paragraph flow and justification when journal styling is applied.

## 0.9.1

- Added per-reference save actions to online reference review, alongside save-all.
- Preserve explicit justification for structured book paragraphs with a heading and body separated by a manual line break.

## 0.9.0

- Added five journal page design systems with editable journal-specific cover and front-matter text and custom colours.
- Added online reference lookup through Crossref and OpenAlex, with Google Books for books, and editor-approved MLA 9 formatting.
- Fixed book body paragraphs beside floating pictures so they follow the selected justification setting.

## 0.8.0

- Prevent stretched spacing in book chapter paragraphs that wrap around floating pictures.
- Keep rounded audio callout text, borders and QR images aligned when fitting Word chapters to book pages.
- Scale floating object offsets against the available page area and preserve negative offsets used by border shapes.

## 0.7.3

- Scale inline and floating Word images and text boxes in proportion to the source-to-output page size, preserving aspect ratios and keeping page-anchored objects within the selected margins.
- Preserve short headings, poem lines, quiz choices, lists and manually arranged text when applying body alignment and paragraph spacing, preventing stretched word spacing.
- Invalidate cached journal article layouts so existing Word articles rebuild with the revised image scaling and alignment rules.

## 0.7.1

- Scaled inline and floating Word images and text boxes in proportion to the source-to-output page size, preserving aspect ratios and keeping page-anchored objects within margins.
- Added left, centre, right and justified paragraph alignment, plus paragraph spacing controls, for books and journals while preserving short headings, poem lines, lists and manually arranged text.
- Added chapter page references in the book contents, Roman-numbered front matter, Arabic chapter pagination, and alternating book-title/chapter running heads.
- Added book settings to toggle page numbers and running heads and to choose outside-corner or centred page numbers; ensured journal Contents pages receive a footer number.

## 0.7.0

- Added separate book layout settings for A5, A4, B5 and common trade sizes, with independent inside, outside, top and bottom margins.
- Added book typography controls for body and heading fonts, title and heading sizes, body size and line spacing.
- Added an option to start each chapter on a right-hand page by inserting blank pages when needed.
- Made Word and ODT chapters use the selected book page size, margins and typography; fitted PDF chapters to the same page size and printable area.
- Unified front matter and chapter page sizes so exported books no longer mix A4 chapters with A5 front matter.

## 0.6.0

- Added drag-and-drop chapter import to Book Publishing, matching the existing drag-and-drop article import for journals.
- Added a book-logo choice to copy the active journal logo or select a different logo for the book.
- Replaced the stacked front and back matter fields with full-page tabs and a separate save action for each section.
- Fixed cover metadata so month and year stay together on the same line, and refined sparse-page OCR detection to avoid flagging short title pages.
- Improved repeated chapter removal by removing only the selected chapter row from the Book screen.

## 0.5.0

- Added a two-stage PDF workflow: OCR scanned pages per article, extract text into an editable layout draft, review it, then apply the issue-wide style. Submitted PDFs remain unchanged.
- Made issue-wide typography easier to find under Layout → Issue-wide fonts, including body size, heading font and per-script font/size mappings.
- Added cover options to keep the journal name on one line and combine volume, issue, month and year into one line, reflected in the live preview and generated cover.
- Prevented mouse-wheel scrolling from changing numeric fields and closed dropdowns throughout the application.
- Reworked Export into a compact Outputs strip above equally sized, side-by-side Checks and Results panes.
- Made the article details window fit the available screen height and scroll its form while keeping the title bar and actions visible.

## 0.4.2

- Added issue-wide font and size normalization for Word articles, with per-script font and size settings for bilingual issues.
- Added optional OCR for scanned PDFs through OCRmyPDF and Tesseract, preserving the submitted PDF and creating a searchable working copy.
- Changed article opening-page headers to show the journal name instead of repeating the article title; moved citation details below the header rule.
- Kept top-corner cover logos inside the top colour band and matched logo placement between preview and exported cover.
- Made the Export tab's Outputs, Checks and results sections vertically resizable, improved check-message wrapping, and increased the initial window size.

## 0.4.1

- Added a searchable past-issues archive with actions to reopen an issue, open its output folder, or open its electronic issue PDF.
- Added 14 vector-inspired patterns to generated front and back covers, plus per-line top, bottom or hide placement for cover details.
- Made the journal's selected logo available directly to cover design and refined its small top-corner placement.
- Added print defaults and stopped mouse-wheel scrolling from changing cover and print numeric fields; added header defaults.
- Made the Review split adjustable, set its table and live preview to a balanced layout, and resized preview pages with the pane.

## 0.4.0

- Added the selected journal logo to covers and book title pages, with top-left, top-right, middle and watermark placement.
- Added line-by-line top, bottom or hide choices for journal cover details and horizontal stripe, square and rugged patterns.
- Added print defaults and prevented mouse-wheel changes to numeric cover and print settings.
- Added live front-cover and inside-page previews that respond to selection and layout changes.
- Added A3 page layout support and explicit A5-on-A4 and A4-on-A3 booklet print arrangements.
- Prevented dropdown selections in Page and fonts from changing when the mouse wheel passes over them.
- Replaced the simple About popup with About, version history and project credits pages.

## Earlier releases

See the **Version history** tab under Help → About for release summaries from 0.1.0 through 0.9.10.
