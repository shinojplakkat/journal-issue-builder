"""Submission register, double-blind peer review, plagiarism record and author proofs.

Everything is kept in the journal folder:

    <journal>/editorial/
        register.json              submissions and reviewers
        <manuscript no>/           the received files, blind copy, reports, letters

There are no reviewer logins: the office sends the anonymised copy to each
reviewer and records the report here.
"""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from docx.oxml.ns import qn

from .settings.load_save import JournalFolder, read_json, safe_name, write_json
from .settings.models import Record

IN_ISSUE = "In issue"
STATUSES = ["Received", "Under plagiarism check", "Under review", "Revision requested", "Revised",
            "Accepted", IN_ISSUE, "Rejected", "Withdrawn", "Published"]
RECOMMENDATIONS = ["", "Accept", "Minor revision", "Major revision", "Reject"]


@dataclass
class Review(Record):
    reviewer_id: str = ""
    sent: str = ""            # dates as YYYY-MM-DD
    due: str = ""
    returned: str = ""
    recommendation: str = ""
    comments: str = ""        # summary of the report for the editor
    report_file: str = ""     # inside the manuscript folder

    def overdue(self, today: date | None = None) -> bool:
        if self.returned or not self.due:
            return False
        try:
            return date.fromisoformat(self.due) < (today or date.today())
        except ValueError:
            return False


@dataclass
class Plagiarism(Record):
    tool: str = ""            # e.g. iThenticate, DrillBit, Turnitin
    checked: str = ""
    similarity: float | None = None
    report_file: str = ""
    note: str = ""


@dataclass
class Proof(Record):
    sent: str = ""
    returned: str = ""
    corrections: str = ""
    proof_file: str = ""


@dataclass
class Submission(Record):
    _list_types = {"reviews": Review}

    number: str = ""          # manuscript number, e.g. SJ-2027-001
    received: str = ""
    title: str = ""
    language: str = "English"  # English or Malayalam
    authors: str = ""         # as sent; hidden from reviewers
    corresponding_email: str = ""
    article_type: str = "Research article"
    status: str = "Received"
    files: list[str] = field(default_factory=list)   # received versions, newest last
    blind_file: str = ""      # anonymised copy sent to reviewers
    reviews: list[Review] = field(default_factory=list)
    plagiarism: Plagiarism = field(default_factory=Plagiarism)
    proof: Proof = field(default_factory=Proof)
    decision: str = ""
    decision_date: str = ""
    published: str = ""       # date the issue came out
    issue_label: str = ""     # issue it is (or was published) in
    issue_folder: str = ""    # that issue's folder name (stays right if the month is changed)
    article_id: str = ""      # article id in that issue
    notes: str = ""

    @property
    def accepted_date(self) -> str:
        return self.decision_date if self.decision == "Accepted" else ""


@dataclass
class Reviewer(Record):
    id: str = ""
    name: str = ""
    email: str = ""
    affiliation: str = ""
    expertise: str = ""
    active: bool = True


@dataclass
class Register(Record):
    _list_types = {"submissions": Submission, "reviewers": Reviewer}

    version: int = 1
    prefix: str = "MS"
    submissions: list[Submission] = field(default_factory=list)
    reviewers: list[Reviewer] = field(default_factory=list)


class Editorial:
    """The editorial register of one journal."""

    def __init__(self, journal: JournalFolder):
        self.journal = journal
        self.root = journal.root / "editorial"
        self.file = self.root / "register.json"

    def load(self) -> Register:
        return Register.from_dict(read_json(self.file)) if self.file.is_file() else Register()

    def save(self, register: Register) -> None:
        write_json(self.file, register.to_dict())

    def folder(self, submission: Submission) -> Path:
        path = self.root / safe_name(submission.number, 60)
        path.mkdir(parents=True, exist_ok=True)
        return path

    # ------------------------------------------------------------------ submissions

    def next_number(self, register: Register, year: int | None = None) -> str:
        year = year or date.today().year
        used = [s.number for s in register.submissions if s.number.startswith(f"{register.prefix}-{year}-")]
        n = 1 + max((int(u.rsplit("-", 1)[-1]) for u in used if u.rsplit("-", 1)[-1].isdigit()), default=0)
        return f"{register.prefix}-{year}-{n:03d}"

    def add_submission(self, register: Register, source: Path | None, **details) -> Submission:
        submission = Submission(number=self.next_number(register), received=date.today().isoformat(), **details)
        register.submissions.append(submission)
        if source is not None:
            self.add_version(submission, source)
        return submission

    def add_version(self, submission: Submission, source: Path) -> Path:
        """Keep a received (or revised) manuscript file; the author's file is copied, never moved."""
        folder = self.folder(submission)
        version = len(submission.files) + 1
        target = folder / f"{submission.number}_v{version}{Path(source).suffix.lower()}"
        shutil.copyfile(source, target)
        submission.files.append(target.name)
        if version > 1 and submission.status == "Revision requested":
            submission.status = "Revised"
        return target

    def latest_file(self, submission: Submission) -> Path | None:
        if not submission.files:
            return None
        path = self.folder(submission) / submission.files[-1]
        return path if path.is_file() else None

    def make_blind_copy(self, submission: Submission) -> Path:
        """Anonymised Word copy for double-blind review (see blind_copy)."""
        source = self.latest_file(submission)
        if source is None:
            raise ValueError("No manuscript file has been added to this submission.")
        target = self.folder(submission) / f"{submission.number}_blind{source.suffix.lower() if source.suffix.lower() == '.docx' else '.docx'}"
        blind_copy(source, target, [a.strip() for a in re.split(r",|;|\band\b", submission.authors) if a.strip()])
        submission.blind_file = target.name
        return target

    # ------------------------------------------------------------------ reviewers

    def add_reviewer(self, register: Register, name: str, email: str = "", affiliation: str = "",
                     expertise: str = "") -> Reviewer:
        n = 1 + max((int(r.id[1:]) for r in register.reviewers if r.id[1:].isdigit()), default=0)
        reviewer = Reviewer(id=f"R{n:03d}", name=name.strip(), email=email.strip(),
                            affiliation=affiliation.strip(), expertise=expertise.strip())
        register.reviewers.append(reviewer)
        return reviewer

    def send_for_review(self, submission: Submission, reviewer: Reviewer, days: int = 21) -> Review:
        today = date.today()
        review = Review(reviewer_id=reviewer.id, sent=today.isoformat(),
                        due=(today + timedelta(days=days)).isoformat())
        submission.reviews.append(review)
        if submission.status in ("Received", "Under plagiarism check", "Revised"):
            submission.status = "Under review"
        return review

    def attach(self, submission: Submission, source: Path, label: str) -> str:
        """Store a report or other file in the manuscript folder; returns its stored name."""
        target = self.folder(submission) / f"{submission.number}_{safe_name(label, 30)}{Path(source).suffix.lower()}"
        shutil.copyfile(source, target)
        return target.name


def reviewer_by_id(register: Register, reviewer_id: str) -> Reviewer | None:
    return next((r for r in register.reviewers if r.id == reviewer_id), None)


def name_patterns(names: list[str]) -> list[re.Pattern]:
    """Full names first, then surnames (longer than 3 letters) on their own."""
    patterns = [re.compile(r"\s+".join(re.escape(w) for w in name.split()), re.IGNORECASE)
                for name in sorted(names, key=len, reverse=True)]
    patterns += [re.compile(r"(?<![\w\u0D00-\u0D7F])" + re.escape(name.split()[-1]) + r"(?![\w\u0D00-\u0D7F])")
                 for name in names if len(name.split()) > 1 and len(name.split()[-1]) > 3]
    return patterns


def replace_in_paragraph(paragraph, patterns: list[re.Pattern], mark: str = "[Author]") -> bool:
    """Replace matches across the paragraph's text runs, keeping the formatting
    of the run where each match starts."""
    texts = [t for t in paragraph.iter(qn("w:t"))]
    if not texts:
        return False
    whole = "".join(t.text or "" for t in texts)
    spans = []
    for pattern in patterns:
        for match in pattern.finditer(whole):
            if not any(match.start() < e and s < match.end() for s, e in spans):
                spans.append((match.start(), match.end()))
    if not spans:
        return False
    spans.sort()
    # Map each character to its w:t element.
    owner = []
    for index, t in enumerate(texts):
        owner += [index] * len(t.text or "")
    new = [list(t.text or "") for t in texts]
    offsets = []
    position = 0
    for t in texts:
        offsets.append(position)
        position += len(t.text or "")
    for start, end in reversed(spans):
        first = owner[start]
        for char in range(start, end):
            index = owner[char]
            new[index][char - offsets[index]] = ""
        new[first][start - offsets[first]] = mark
    for t, chars in zip(texts, new):
        t.text = "".join(chars)
        t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    return True


def blind_copy(source: Path, target: Path, author_names: list[str]) -> int:
    """Copy a manuscript with the authors' identity removed (double-blind review).

    Removes the author, affiliation, ORCID and e-mail paragraphs found by the
    analyser, replaces the authors' names elsewhere (self-citations,
    acknowledgements) with "[Author]", and clears the document properties and
    comments. Returns the number of paragraphs removed. DOC and ODT files are
    converted to DOCX first.
    """
    from docx import Document

    from .analyzer.blocks import analyze_word
    from .importers.docx_reader import clean_copy

    work = target.with_suffix(".tmp.docx")
    if source.suffix.lower() != ".docx":
        from .tools import libreoffice

        converted = libreoffice.convert_one(source, "docx", target.parent / ".convert")
        shutil.move(str(converted), work)
        shutil.rmtree(target.parent / ".convert", ignore_errors=True)
        clean_copy(work, work)
    else:
        clean_copy(source, work)
    blocks, _flags, _size = analyze_word(work)
    identity = {b.i for b in blocks if b.label in ("author", "institution", "orcid", "email")}
    names = [n for n in author_names if len(n.strip()) > 2]
    document = Document(str(work))
    removed = 0
    patterns = name_patterns(names)
    for index in range(len(document.paragraphs) - 1, -1, -1):
        p = document.paragraphs[index]
        if index in identity:
            p._p.getparent().remove(p._p)
            removed += 1
    # Every other paragraph in the file: body, tables, text boxes, headers,
    # footers, footnotes and endnotes. Names split over several runs are found
    # on the paragraph's whole text.
    for part in document.part.package.iter_parts():
        partname = str(part.partname)
        if not (partname.startswith("/word/") and partname.endswith(".xml")):
            continue
        element = getattr(part, "element", None)
        if element is None:
            element = getattr(part, "_element", None)
        if element is None:
            continue
        for paragraph in element.iter(qn("w:p")):
            replace_in_paragraph(paragraph, patterns)
    props = document.core_properties
    props.author = ""
    props.last_modified_by = ""
    props.comments = ""
    document.save(str(target))
    work.unlink(missing_ok=True)
    return removed
