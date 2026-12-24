"""Journal statistics and the author database / author index, offline.

Everything is read from the journal folder: published issues (their article
files) and the editorial register (submissions and reviews).
"""

from __future__ import annotations

import csv
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

from .settings.load_save import JournalFolder
from .settings.models import Article, Author

MALAYALAM = re.compile(r"[ഀ-ൿ]")


def _language(article: Article) -> str:
    from .outputs.metadata import language_name

    return language_name(article)


def _days(start: str, end: str) -> int | None:
    try:
        return (date.fromisoformat(end[:10]) - date.fromisoformat(start[:10])).days
    except (TypeError, ValueError):
        return None


def _median(values: list[int]) -> float | None:
    if not values:
        return None
    values = sorted(values)
    middle = len(values) // 2
    return float(values[middle]) if len(values) % 2 else (values[middle - 1] + values[middle]) / 2


# --------------------------------------------------------------------------- statistics

@dataclass
class Statistics:
    issues: list[dict] = field(default_factory=list)          # label, articles, pages
    by_year: dict[int, dict] = field(default_factory=dict)    # year -> counts
    by_language: Counter = field(default_factory=Counter)
    by_type: Counter = field(default_factory=Counter)
    submissions: dict = field(default_factory=dict)            # received, accepted, rejected, ...
    days_to_decision: float | None = None
    days_to_publication: float | None = None
    reviews_sent: int = 0
    reviews_returned: int = 0
    reviews_overdue: int = 0
    review_days: float | None = None
    plagiarism_checked: int = 0
    authors: int = 0
    institutions: int = 0

    def rows(self) -> list[tuple[str, str]]:
        """Plain (measure, value) rows for the screen and the CSV file."""
        def num(value) -> str:
            return "-" if value is None else (f"{value:.0f}" if isinstance(value, float) else str(value))

        rows = [("Issues", str(len(self.issues))),
                ("Articles published", str(sum(i["articles"] for i in self.issues))),
                ("Pages published", str(sum(i["pages"] for i in self.issues))),
                ("Different authors", str(self.authors)),
                ("Different institutions", str(self.institutions))]
        rows += [(f"Articles in {lang}", str(n)) for lang, n in sorted(self.by_language.items())]
        rows += [(f"{kind}s", str(n)) for kind, n in sorted(self.by_type.items())]
        if self.submissions:
            total = self.submissions.get("total", 0)
            accepted = self.submissions.get("accepted", 0)
            rejected = self.submissions.get("rejected", 0)
            decided = accepted + rejected
            rows += [("Submissions received", str(total)),
                     ("Accepted", str(accepted)),
                     ("Rejected (including desk rejections)", str(rejected)),
                     ("Acceptance rate", f"{100 * accepted / decided:.0f}%" if decided else "-"),
                     ("Still in process", str(self.submissions.get("open", 0))),
                     ("Median days, submission to decision", num(self.days_to_decision)),
                     ("Median days, submission to publication", num(self.days_to_publication)),
                     ("Review reports requested", str(self.reviews_sent)),
                     ("Review reports received", str(self.reviews_returned)),
                     ("Review reports overdue now", str(self.reviews_overdue)),
                     ("Median days a reviewer takes", num(self.review_days)),
                     ("Plagiarism checks recorded", str(self.plagiarism_checked))]
        for year in sorted(self.by_year):
            counts = self.by_year[year]
            rows.append((f"{year}: submissions / accepted / published",
                         f"{counts.get('received', 0)} / {counts.get('accepted', 0)} / {counts.get('published', 0)}"))
        return rows


def collect(journal: JournalFolder) -> Statistics:
    stats = Statistics()
    authors: set[str] = set()
    institutions: set[str] = set()
    for issue_folder in journal.list_issues():
        try:
            issue = issue_folder.load()
            articles = [a for a in issue_folder.load_articles(issue) if a.import_status == "ok"]
        except (OSError, ValueError):
            continue
        pages = sum((a.end_page - a.start_page + 1) if a.start_page is not None and a.end_page is not None
                    else a.page_count for a in articles)
        stats.issues.append({"label": issue.label, "year": issue.year, "articles": len(articles), "pages": pages})
        stats.by_year.setdefault(issue.year, Counter())["published"] += len(articles)
        for article in articles:
            stats.by_language[_language(article)] += 1
            stats.by_type[article.type or "Article"] += 1
            for author in article.authors:
                if author.name.strip():
                    authors.add(author_key(author))
                if author.affiliation.strip():
                    institutions.add(_institution(author.affiliation))
    stats.authors, stats.institutions = len(authors), len(institutions)

    from .editorial import Editorial

    try:
        register = Editorial(journal).load()
    except (OSError, ValueError):
        register = None
    if register is not None and register.submissions:
        counts = Counter()
        decision_days, publication_days, review_days = [], [], []
        today = date.today()
        for sub in register.submissions:
            counts["total"] += 1
            year = int(sub.received[:4]) if sub.received[:4].isdigit() else None
            if year:
                stats.by_year.setdefault(year, Counter())["received"] += 1
            if sub.status in ("Accepted", "In issue", "Published"):
                counts["accepted"] += 1
                if year:
                    stats.by_year[year]["accepted"] += 1
            elif sub.status == "Rejected":
                counts["rejected"] += 1
            elif sub.status != "Withdrawn":
                counts["open"] += 1
            if sub.decision_date:
                d = _days(sub.received, sub.decision_date)
                if d is not None and d >= 0:
                    decision_days.append(d)
            if sub.status == "Published" and sub.published:
                d = _days(sub.received, sub.published)
                if d is not None and d >= 0:
                    publication_days.append(d)
            for review in sub.reviews:
                if review.sent:
                    stats.reviews_sent += 1
                if review.returned:
                    stats.reviews_returned += 1
                    d = _days(review.sent, review.returned)
                    if d is not None and d >= 0:
                        review_days.append(d)
                elif review.overdue(today):
                    stats.reviews_overdue += 1
            if sub.plagiarism.checked:
                stats.plagiarism_checked += 1
        stats.submissions = dict(counts)
        stats.days_to_decision = _median(decision_days)
        stats.days_to_publication = _median(publication_days)
        stats.review_days = _median(review_days)
    return stats


def write_csv(stats: Statistics, target: Path) -> Path:
    with open(target, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Measure", "Value"])
        writer.writerows(stats.rows())
        writer.writerow([])
        writer.writerow(["Issue", "Year", "Articles", "Pages"])
        for issue in stats.issues:
            writer.writerow([issue["label"], issue["year"], issue["articles"], issue["pages"]])
    return target


# --------------------------------------------------------------------------- authors

def _fold(text: str) -> str:
    text = re.sub(r"(?<![\u0D00-\u0D7F])(ശ്രീമതി|ശ്രീ|ഡോ|പ്രൊഫ|പ്രൊ)\s*\.", " ", text)   # Smt., Shri, Dr., Prof.
    text = re.sub(r"(?<![\u0900-\u097F])(श्रीमती|श्री|डॉ|डा|प्रो|आचार्य)\s*\.", " ", text)    # the same in Devanagari
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c) or MALAYALAM.match(c)
                   or "\u0900" <= c <= "\u097F")
    text = re.sub(r"\b(dr|prof|mr|mrs|ms|shri|smt|rev|fr|sr)\b\.?", " ", text.casefold())
    return re.sub(r"[^\wഀ-ൿ\u0900-\u097F]+", " ", text).strip()


def author_key(author: Author) -> str:
    """One person: the ORCID iD when known, else the folded name."""
    orcid = re.search(r"\d{4}-\d{4}-\d{4}-\d{3}[\dXx]", author.orcid or "")
    return orcid.group(0).upper() if orcid else _fold(author.name)


def _institution(text: str) -> str:
    return _fold(text.split(";")[0])


@dataclass
class AuthorRecord:
    name: str
    orcid: str = ""
    email: str = ""
    affiliation: str = ""
    articles: list[dict] = field(default_factory=list)   # title, issue, pages, year, volume, number


def author_database(journal: JournalFolder) -> list[AuthorRecord]:
    """Every author who published in the journal, newest details kept."""
    people: dict[str, AuthorRecord] = {}
    for issue_folder in journal.list_issues():
        try:
            issue = issue_folder.load()
            articles = issue_folder.load_articles(issue)
        except (OSError, ValueError):
            continue
        for article in articles:
            if article.import_status != "ok":
                continue
            pages = ""
            if article.start_page is not None:
                pages = str(article.start_page) if article.end_page in (None, article.start_page) \
                    else f"{article.start_page}–{article.end_page}"
            for author in article.authors:
                if not author.name.strip():
                    continue
                key = author_key(author)
                record = people.setdefault(key, AuthorRecord(author.name.strip()))
                # Later issues carry the newer contact details.
                record.name = author.name.strip() or record.name
                record.orcid = author.orcid or record.orcid
                record.email = author.email or record.email
                record.affiliation = author.affiliation or record.affiliation
                record.articles.append({"title": article.title, "issue": issue.label, "pages": pages,
                                        "year": issue.year, "volume": issue.volume, "number": issue.number})
    return sorted(people.values(), key=lambda r: sort_name(r.name))


def sort_name(name: str) -> str:
    """Surname first for sorting ('Radhika Menon' → 'menon radhika', 'Shinoj P.V.' → 'shinoj p v')."""
    from .settings.names import given_and_surname

    given, surname = given_and_surname(name)
    return f"{_fold(surname)} {_fold(given)}".strip()


def index_name(name: str) -> str:
    """'Radhika Menon' → 'Menon, Radhika'; 'Shinoj P.V.' → 'Shinoj, P.V.'. Malayalam and Devanagari
    names stay as written (without Dr. and the like)."""
    from .settings.names import given_and_surname, words

    if MALAYALAM.search(name) or re.search(r"[\u0900-\u097F]", name):
        return " ".join(words(name)) or name.strip()
    if len(words(name)) < 2:
        return " ".join(words(name))
    given, surname = given_and_surname(name)
    return f"{surname}, {given}"


def volume_author_index(journal: JournalFolder, volume: int, target: Path, journal_title: str = "") -> Path:
    """A Word document: every author of the volume with their articles and pages."""
    from docx import Document
    from docx.shared import Pt

    from .builder.word_layout import set_run_font

    entries: dict[str, list[str]] = defaultdict(list)
    names: dict[str, str] = {}
    for issue_folder in journal.list_issues():
        issue = issue_folder.load()
        if issue.volume != volume:
            continue
        for article in issue_folder.load_articles(issue):
            if article.import_status != "ok":
                continue
            pages = "" if article.start_page is None else (
                str(article.start_page) if article.end_page in (None, article.start_page)
                else f"{article.start_page}–{article.end_page}")
            for author in article.authors:
                if not author.name.strip():
                    continue
                key = author_key(author)
                names[key] = author.name.strip()
                entries[key].append(f"{article.title} (No. {issue.number}{', pp. ' + pages if pages else ''})")
    document = Document()
    heading = document.add_paragraph()
    run = heading.add_run(f"{journal_title + ', ' if journal_title else ''}Volume {volume}: Author Index")
    set_run_font(run, "Liberation Serif", 14, "Manjari")
    run.bold = True
    for key in sorted(entries, key=lambda k: sort_name(names[k])):
        para = document.add_paragraph()
        para.paragraph_format.space_after = Pt(4)
        name = para.add_run(index_name(names[key]))
        set_run_font(name, "Liberation Serif", 10.5, "Manjari")
        name.bold = True
        for title in entries[key]:
            line = document.add_paragraph()
            line.paragraph_format.left_indent = Pt(14)
            line.paragraph_format.space_after = Pt(2)
            set_run_font(line.add_run(title), "Liberation Serif", 10, "Manjari")
    target.parent.mkdir(parents=True, exist_ok=True)
    document.save(target)
    return target


def write_author_csv(records: list[AuthorRecord], target: Path) -> Path:
    with open(target, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["Name", "ORCID", "E-mail", "Affiliation", "Articles", "Published in"])
        for r in records:
            writer.writerow([r.name, r.orcid, r.email, r.affiliation, len(r.articles),
                             "; ".join(f"{a['issue']}: {a['title']}" for a in r.articles)])
    return target
