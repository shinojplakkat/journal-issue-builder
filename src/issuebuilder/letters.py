"""Letters and certificates made from the journal details (Word and PDF).

The program only makes the files; the office sends them. Names and titles
in Malayalam print correctly (LibreOffice makes the PDF).
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Mm, Pt, RGBColor

from .builder.word_layout import set_run_font
from .editorial import Reviewer, Submission, reviewer_by_id
from .settings.designs import palette
from .settings.models import Article, IssueSettings, JournalSettings
from .tools import libreoffice

KINDS = {
    "acknowledgement": "Acknowledgement of receipt",
    "review_request": "Request to review",
    "revision": "Revision request",
    "acceptance": "Acceptance letter",
    "rejection": "Decision letter (not accepted)",
    "proof": "Author proof letter",
    "certificate": "Certificate of publication",
}


def _today() -> str:
    return date.today().strftime("%d %B %Y")


def _fmt(value: str) -> str:
    try:
        return date.fromisoformat(value).strftime("%d %B %Y")
    except (TypeError, ValueError):
        return value or ""


class _Letter:
    def __init__(self, journal: JournalSettings, logo: Path | None, indic_font: str = "Manjari"):
        self.journal = journal
        self.indic = indic_font
        self.doc = Document()
        section = self.doc.sections[0]
        section.page_width, section.page_height = Mm(210), Mm(297)
        for side in ("left_margin", "right_margin"):
            setattr(section, side, Mm(25))
        section.top_margin, section.bottom_margin = Mm(18), Mm(20)
        primary = palette(journal)[0].lstrip("#")
        self.colour = RGBColor.from_string(primary.upper())
        head = self.doc.paragraphs[0] if self.doc.paragraphs else self.doc.add_paragraph()
        head.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if logo is not None and logo.is_file():
            head.add_run().add_picture(str(logo), height=Mm(16))
            head = self.doc.add_paragraph()
            head.alignment = WD_ALIGN_PARAGRAPH.CENTER
        self._run(head, journal.title, 15, bold=True, colour=self.colour)
        sub = self.para(align=WD_ALIGN_PARAGRAPH.CENTER, after=2)
        issns = "   ".join(x for x in (f"ISSN {journal.print_issn} (Print)" if journal.print_issn else "",
                                       f"ISSN {journal.e_issn} (Online)" if journal.e_issn else "") if x)
        self._run(sub, issns, 9)
        contact = self.para(align=WD_ALIGN_PARAGRAPH.CENTER, after=10)
        self._run(contact, "  ·  ".join(x for x in (journal.publisher, journal.address, journal.website,
                                                   journal.email) if x), 8.5)
        rule = self.para(after=10)
        self._run(rule, "_" * 78, 8, colour=self.colour)

    def _run(self, p, text: str, size: float, bold: bool = False, italic: bool = False, colour=None):
        run = p.add_run(text)
        set_run_font(run, "Liberation Serif", size, self.indic)
        run.font.bold, run.font.italic = bold, italic
        if colour is not None:
            run.font.color.rgb = colour
        return run

    def para(self, text: str = "", size: float = 11, bold: bool = False, italic: bool = False,
             align=WD_ALIGN_PARAGRAPH.LEFT, after: float = 6):
        p = self.doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.space_after = Pt(after)
        if text:
            self._run(p, text, size, bold, italic)
        return p

    def signature(self, closing: bool = True) -> None:
        self.para("Yours sincerely," if closing else "", after=28)
        self.para(self.journal.editor_in_chief or "Editor", bold=True, after=0)
        self.para(f"Editor-in-Chief, {self.journal.title}", after=0)

    def save(self, target: Path) -> Path:
        target.parent.mkdir(parents=True, exist_ok=True)
        self.doc.save(str(target))
        return target


def make_letter(kind: str, journal: JournalSettings, logo: Path | None, folder: Path, *,
                submission: Submission | None = None, reviewer: Reviewer | None = None,
                article: Article | None = None, issue: IssueSettings | None = None,
                register=None, extra: str = "", pdf: bool = True) -> list[Path]:
    """Write one letter as DOCX (and PDF). Returns the files made."""
    letter = _Letter(journal, logo)
    letter.para(f"Date: {_today()}", align=WD_ALIGN_PARAGRAPH.RIGHT)
    ms = submission.number if submission else ""
    title = (submission.title if submission else "") or (article.title if article else "")

    if kind == "review_request":
        assert submission is not None and reviewer is not None
        review = next((r for r in reversed(submission.reviews) if r.reviewer_id == reviewer.id), None)
        letter.para(f"Dear {reviewer.name},")
        letter.para(f"I would be grateful if you could review the manuscript {ms}, “{title}”, submitted to "
                    f"{journal.title}. The journal follows double-blind peer review: the attached copy does "
                    "not show the authors' names, and your identity will not be disclosed to the authors.")
        if review and review.due:
            letter.para(f"Kindly send your report by {_fmt(review.due)}, with one of these recommendations: "
                        "accept, minor revision, major revision or reject.")
        letter.para("If you are unable to review it, or have a conflict of interest, please let us know "
                    "at the earliest.")
    elif kind == "acknowledgement":
        assert submission is not None
        letter.para(f"Dear {submission.authors or 'Author'},")
        letter.para(f"We acknowledge with thanks the receipt of your manuscript “{title}” on "
                    f"{_fmt(submission.received)}. Its reference number is {ms}; please quote it in all "
                    "correspondence.")
        letter.para("The manuscript will be checked for originality and, if suitable, sent for double-blind "
                    "peer review. We will inform you of the decision.")
    elif kind == "revision":
        assert submission is not None
        letter.para(f"Dear {submission.authors or 'Author'},")
        letter.para(f"Your manuscript {ms}, “{title}”, has been reviewed. The reviewers have suggested "
                    "revisions before it can be considered further. Their comments are given below.")
        for n, review in enumerate([r for r in submission.reviews if r.returned], 1):
            letter.para(f"Reviewer {n}: {review.recommendation or 'Comments'}", bold=True, after=2)
            letter.para(review.comments or "(See the attached report.)", size=10.5)
        letter.para("Please send the revised manuscript with a note explaining how each comment was addressed.")
    elif kind in ("acceptance", "rejection"):
        assert submission is not None
        letter.para(f"Dear {submission.authors or 'Author'},")
        if kind == "acceptance":
            letter.para(f"I am pleased to inform you that your manuscript {ms}, “{title}”, has been accepted "
                        f"for publication in {journal.title} after double-blind peer review.")
            if submission.issue_label:
                letter.para(f"It is scheduled for {submission.issue_label}. You will receive the proof before "
                            "publication.")
        else:
            letter.para(f"Thank you for submitting your manuscript {ms}, “{title}”, to {journal.title}. After "
                        "careful consideration and peer review, we regret that we are unable to accept it "
                        "for publication.")
            letter.para("We appreciate your interest in the journal and hope you will consider it for future work.")
    elif kind == "proof":
        name = (article.author_names if article else "") or (submission.authors if submission else "") or "Author"
        letter.para(f"Dear {name},")
        letter.para(f"Please find attached the proof of your article “{title}”. Kindly check it carefully and "
                    "send any corrections within five days. Only corrections of errors can be made at this stage.")
    elif kind == "certificate":
        assert article is not None and issue is not None
        letter.doc.paragraphs[-1].text = ""
        letter.para("CERTIFICATE OF PUBLICATION", size=18, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER, after=18)
        letter.para("This is to certify that the article", align=WD_ALIGN_PARAGRAPH.CENTER)
        letter.para(f"“{article.title}”", size=13, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        letter.para("by", align=WD_ALIGN_PARAGRAPH.CENTER)
        letter.para(article.author_names or "the author", size=13, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
        pages = f", pages {article.start_page}–{article.end_page}" if article.start_page else ""
        letter.para(f"has been published in {journal.title}, {issue.label}{pages}, after double-blind peer review.",
                    align=WD_ALIGN_PARAGRAPH.CENTER)
        if article.doi:
            letter.para(f"DOI: https://doi.org/{article.doi}", align=WD_ALIGN_PARAGRAPH.CENTER)
        letter.para(f"Date: {_today()}", align=WD_ALIGN_PARAGRAPH.CENTER, after=40)
    if extra:
        letter.para(extra)
    letter.signature(closing=kind != "certificate")

    who = reviewer.id if reviewer else (ms or (article.id if article else "letter"))
    base = folder / f"{who}_{kind}_{date.today().isoformat()}"
    files = [letter.save(base.with_suffix(".docx"))]
    if pdf:
        try:
            files.append(libreoffice.convert_one(files[0], "pdf", folder))
        except Exception:
            pass   # the Word file is still there
    return files


__all__ = ["KINDS", "make_letter", "reviewer_by_id"]
