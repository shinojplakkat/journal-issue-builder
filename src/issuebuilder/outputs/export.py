"""The Export button: checks, then every chosen output, then a log (blueprint 8)."""

from __future__ import annotations

import copy
import json
import platform
import traceback
from dataclasses import dataclass, field
from datetime import datetime
import shutil
from pathlib import Path
from typing import Callable

from .. import __version__
from ..assembler.blank_pages import required_total
from ..assembler.issue import PageSpec, Plan, make_plan
from ..checks.validation import Finding, check_issue
from ..cover import wrap
from ..settings.defaults import PAPER_SIZES_MM, SHEET_FOR_BOOKLET
from ..settings.load_save import IssueFolder, JournalFolder
from ..settings.models import GLUE
from ..tools import ghostscript
from ..pdfops import inspect, pdfa
from . import calibration, electronic, metadata, offprint, printing


@dataclass
class ExportResult:
    ok: bool = True
    files: list[Path] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    log: Path | None = None


def padded_for_binding(plan: Plan, mode: str) -> Plan:
    """The print plan: same pages, plus blank pages at the end for the binding mode."""
    printed = copy.copy(plan)
    pages = list(plan.pages)
    total = required_total(len(pages), mode)
    last_number = next((p.number for p in reversed(pages) if p.number is not None), 0) or 0
    for k in range(total - len(pages)):
        pages.append(PageSpec("blank", role="blank", element="end padding", number=last_number + k + 1,
                              print_number=False))
    printed.pages = pages
    return printed


OLD_FILES_DIR = "_old_files"


def _set_aside_old_outputs(out: Path, options, name: str) -> int:
    """Move the files an earlier export made, for the outputs about to be made again, into
    output/_old_files (emptied first). Files left from other settings (for example a stapled print
    file after changing to glue binding) would otherwise sit next to the new ones."""
    patterns: list[str] = []
    if options.electronic_issue:
        patterns += [f"{name}_electronic_issue*.pdf"]
    if options.electronic_articles:
        patterns += ["articles/**/*.pdf"]
    if options.publishing_files:
        patterns += ["publishing/**/*"]
    if options.print_interior:
        patterns += [f"print/{name}_print_interior_*.pdf"]
    if options.print_cover:
        patterns += [f"print/{name}_cover_*.pdf", "print/spine.pdf"]
    if options.print_interior or options.print_cover:
        patterns += ["print/calibration_*.pdf"]
    found = {path for pattern in patterns for path in out.glob(pattern) if path.is_file()}
    if not found:
        return 0
    old = out / OLD_FILES_DIR
    shutil.rmtree(old, ignore_errors=True)
    for path in sorted(found):
        target = old / path.relative_to(out)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.move(str(path), str(target))
        except OSError:
            pass                                   # a file open in a viewer stays; it is overwritten below
    return len(found)


def run_export(journal_folder: JournalFolder, issue_folder: IssueFolder,
               progress: Callable[[str], None] | None = None, *, force: bool = False,
               offprints: bool = False, offprint_print: bool = False) -> ExportResult:
    say = progress or (lambda m: None)
    result = ExportResult()
    journal = journal_folder.load_journal()
    issue = issue_folder.load()
    options = issue.export
    out = issue_folder.output
    out.mkdir(parents=True, exist_ok=True)
    name = issue.slug

    say("Checking")
    result.findings = check_issue(journal_folder, issue_folder)
    errors = [f for f in result.findings if f.level == "error"]
    if errors and not force:
        result.ok = False
        result.notes.append("Export stopped: fix the errors listed under Checks first.")
        return result

    try:
        plan = make_plan(journal_folder, issue_folder, say)
        result.notes += plan.problems
        if not plan.placements:
            result.ok = False
            result.notes.append("No article could be laid out.")
            return result
        _record_pages(issue_folder, plan)
        # Recheck now that every article PDF exists, so raster images in Word
        # submissions are included in the print-resolution report.
        result.findings = check_issue(journal_folder, issue_folder)
        moved = _set_aside_old_outputs(out, options, name)
        if moved:
            result.notes.append(f"{moved} file(s) from the previous export were moved to output/{OLD_FILES_DIR}.")
        say("Making covers")
        covers = wrap.cover_pages(journal_folder, issue_folder, journal, issue)
        result.notes += covers.notes

        if options.electronic_issue:
            say("Making the electronic issue")
            target = out / f"{name}_electronic_issue.pdf"
            result.notes += electronic.electronic_issue(
                plan, journal, issue, covers if options.include_covers_in_electronic else None, target,
                keep_blanks=options.keep_blank_pages, proof=options.proof_watermark)
            result.files.append(target)
            if options.pdfa_electronic:
                say("Making the PDF/A-2b copy")
                pdfa_target = out / f"{name}_electronic_issue_pdfa-2b.pdf"
                ok, message = ghostscript.make_pdfa2b(
                    target, pdfa_target, title=f"{journal.title}, {issue.label}")
                result.notes.append(message)
                if ok:
                    try:
                        restored = pdfa.restore_links(target, pdfa_target)
                        if restored:
                            result.notes.append(f"Preserved {restored} clickable link(s) in the PDF/A copy.")
                        valid, detail = inspect.pdfa2b_structure(pdfa_target)
                    except Exception as error:
                        valid, detail = False, f"Could not safely preserve/check PDF links: {error}"
                    if valid:
                        result.files.append(pdfa_target)
                        result.notes.append(detail)
                    else:
                        pdfa_target.unlink(missing_ok=True)
                        result.notes.append("PDF/A output failed its structural check: " + detail)
        elif options.pdfa_electronic:
            result.notes.append("PDF/A was selected, but the electronic issue PDF is switched off.")
        article_pdfs: dict[str, Path] = {}
        if options.electronic_articles:
            say("Making the article PDFs")
            result.files += electronic.electronic_articles(plan, journal, issue, out / "articles",
                                                           proof=options.proof_watermark, by_article=article_pdfs)
            if options.pdfa_electronic and article_pdfs:
                say("Making PDF/A copies of the article PDFs")
                made = 0
                for source in article_pdfs.values():
                    pdfa_target = source.parent / "pdfa" / f"{source.stem}_pdfa-2b.pdf"
                    ok, message = ghostscript.make_pdfa2b(source, pdfa_target, title=source.stem)
                    if ok:
                        try:
                            pdfa.restore_links(source, pdfa_target)
                            valid, detail = inspect.pdfa2b_structure(pdfa_target)
                        except Exception as error:
                            valid, detail = False, str(error)
                        if valid:
                            result.files.append(pdfa_target)
                            made += 1
                            continue
                        message = detail
                    pdfa_target.unlink(missing_ok=True)
                    result.notes.append(f"No PDF/A copy of {source.name}: {message.splitlines()[0]}")
                if made:
                    result.notes.append(f"Made PDF/A-2b copies of {made} article PDF(s) (articles/pdfa folder).")
        if options.publishing_files:
            say("Making the publishing and indexing files")
            files, notes = metadata.publishing_files([p.article for p in plan.placements], journal, issue,
                                                     out / "publishing", article_pdfs)
            result.files += files
            result.notes += notes

        if options.print_interior or options.print_cover:
            mode = printing.binding_mode(issue)
            printed = padded_for_binding(plan, mode)
            print_dir = out / "print"
            if options.print_interior:
                say("Making the print interior")
                files, notes = printing.print_interior(printed, journal, issue, print_dir, name,
                                                       proof=options.proof_watermark)
                result.files += files
                result.notes += notes
            if options.print_cover:
                say("Making the print cover")
                if mode == GLUE:
                    files, notes, size = wrap.glue_cover(covers, journal, issue, len(printed.pages), print_dir, name)
                    result.notes.append(f"Spine width {size.spine_mm:g} mm for {len(printed.pages)} pages.")
                else:
                    target = print_dir / f"{name}_cover_staple_fold_sheet.pdf"
                    notes = wrap.staple_cover(covers, issue, target)
                    files = [target]
                result.files += files
                result.notes += notes
            say("Making calibration sheets")
            # Only the papers this job is printed on: the interior sheet and the cover sheet.
            size = issue.layout.page_size
            if mode == GLUE:
                interior_paper = size if size in calibration.SHEETS else "A3"
                papers = [(interior_paper, False), ("A3", True)]
            else:
                sheet = SHEET_FOR_BOOKLET.get(size, "A4")
                papers = [(sheet, True)]
            for paper, landscape in papers:
                target = print_dir / f"calibration_{paper}{'_landscape' if landscape else ''}.pdf"
                profile = issue.printing.paper_profiles.get(printing.profile_key(issue.printing, paper), {})
                calibration.calibration_sheet(
                    paper, target, issue.printing.unprintable_edge_mm, landscape,
                    profile.get("duplex", True),
                    printing.flip_edge_for("staple" if landscape else GLUE, issue.printing, paper))
                result.files.append(target)

        if offprints:
            say("Making offprints")
            files, notes = offprint.make_offprints(plan, journal, issue, covers, out / "offprints",
                                                   electronic=True, printed=offprint_print,
                                                   cover_line=issue.cover.offprint_line)
            result.files += files
            result.notes += notes
        for pdf_path in result.files:
            if pdf_path.suffix.lower() != ".pdf" or not pdf_path.is_file():
                continue
            try:
                unembedded = inspect.unembedded_fonts(pdf_path)
                if unembedded:
                    result.findings.append(Finding(
                        "warning", pdf_path.name,
                        "These fonts are not embedded: " + "; ".join(unembedded[:12])
                        + ("; …" if len(unembedded) > 12 else ""),
                    ))
            except Exception as error:
                result.findings.append(Finding("warning", pdf_path.name,
                                               f"Could not inspect embedded fonts: {error}"))
        if result.ok and getattr(options, "final_export", False) and not options.proof_watermark:
            try:
                from ..editorial_sync import mark_published

                count = mark_published(journal_folder, issue_folder)
                if count:
                    result.notes.append(f"{count} submission record(s) marked Published.")
            except Exception as problem:     # the register must never stop an export
                result.notes.append(f"The submission register could not be updated: {problem}")
    except Exception as error:
        result.ok = False
        result.notes.append(f"Export failed: {error}")
        result.notes.append(traceback.format_exc())
    finally:
        result.log = _write_log(out, journal_folder, issue_folder, result, locals().get("plan"))
    say("Done" if result.ok else "Finished with problems")
    return result


def _record_pages(issue_folder: IssueFolder, plan: Plan) -> None:
    """Keep each article's page numbers in its file (citation files, statistics, author index)."""
    for placement in plan.placements:
        article = placement.article
        if (article.start_page, article.end_page) != (placement.first_number, placement.last_number):
            article.start_page, article.end_page = placement.first_number, placement.last_number
            try:
                stored = issue_folder.load_article(article.id)
                stored.start_page, stored.end_page = placement.first_number, placement.last_number
                issue_folder.save_article(stored)
            except (OSError, ValueError):
                pass


def _write_log(out: Path, journal_folder: JournalFolder, issue_folder: IssueFolder,
               result: ExportResult, plan: Plan | None) -> Path:
    issue = issue_folder.load()
    lines = [
        f"Journal Issue Builder {__version__} — export log",
        f"Date: {datetime.now():%Y-%m-%d %H:%M}",
        f"Computer: {platform.system()} {platform.release()}",
        f"Issue: {issue.label}",
        f"Page size: {issue.layout.page_size}; binding: {printing.binding_mode(issue)}",
        "",
    ]
    if plan is not None:
        lines.append(f"Issue pages (without end padding): {len(plan.pages)}")
        for p in plan.placements:
            lines.append(f"  {p.article.id}  pp. {p.pages_label}  {p.article.title}")
        lines.append("")
    if result.findings:
        lines.append("Checks:")
        lines += [f"  [{f.level.upper()}] {f.where}: {f.message}" for f in result.findings]
        lines.append("")
    if result.notes:
        lines.append("Notes:")
        lines += [f"  {n}" for n in result.notes]
        lines.append("")
    lines.append("Files:")
    lines += [f"  {f}" for f in result.files]
    lines += ["", "Settings used:", json.dumps(issue.to_dict(), indent=2, ensure_ascii=False)]
    log = out / "export_log.txt"
    log.write_text("\n".join(lines), encoding="utf-8")
    return log


__all__ = ["run_export", "ExportResult", "PAPER_SIZES_MM"]
