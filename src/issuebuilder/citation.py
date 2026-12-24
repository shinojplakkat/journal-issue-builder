"""'How to cite this article' in MLA 9 and APA 7, for the article's first page.

Each citation is a list of (text, italic) pieces so Word can set the journal
title (and the APA volume) in italics.
"""

from __future__ import annotations

import re

from .settings import names
from .settings.models import Article, IssueSettings, JournalSettings

MALAYALAM = re.compile(r"[ഀ-ൿ]")
TITLES = {"dr", "prof", "mr", "mrs", "ms", "shri", "smt", "rev", "fr", "sr"}
PLACEHOLDER_PAGES = "000–000"

Pieces = list[tuple[str, bool]]


def _words(name: str) -> list[str]:
    return names.words(name)


def _indic(name: str) -> bool:
    return bool(MALAYALAM.search(name) or re.search(r"[\u0900-\u097F]", name))


def _surname_first(name: str) -> str:
    words = _words(name)
    if _indic(name) or len(words) < 2:
        return " ".join(words) or name.strip()
    given, surname = names.given_and_surname(name)
    return f"{surname}, {given}"


def _plain(name: str) -> str:
    return " ".join(_words(name)) or name.strip()


def _initials(name: str) -> str:
    words = _words(name)
    if _indic(name) or len(words) < 2:
        return " ".join(words) or name.strip()
    given, surname = names.given_and_surname(name)
    return f"{surname}, {names.initials(given)}"


def _title(article: Article) -> str:
    title = article.title.strip().rstrip(".")
    if article.subtitle.strip():
        title += f": {article.subtitle.strip().rstrip('.')}"
    return title


def _pages(article: Article) -> str:
    if article.start_page is None:
        return PLACEHOLDER_PAGES
    if article.end_page is None or article.end_page == article.start_page:
        return str(article.start_page)
    return f"{article.start_page}–{article.end_page}"


def mla(article: Article, journal: JournalSettings, issue: IssueSettings) -> Pieces:
    names = [a.name for a in article.authors if a.name.strip()]
    if not names:
        authors = ""
    elif len(names) == 1:
        authors = _surname_first(names[0])
    elif len(names) == 2:
        authors = f"{_surname_first(names[0])}, and {_plain(names[1])}"
    else:
        authors = f"{_surname_first(names[0])}, et al"
    pages = _pages(article)
    pieces: Pieces = []
    if authors:
        pieces.append((authors.rstrip(".") + ". ", False))
    title = _title(article)
    end = "" if title.endswith(("?", "!")) else "."
    pieces.append((f"“{title}{end}” ", False))
    pieces.append((journal.title, True))
    tail = f", vol. {issue.volume}, no. {issue.number}, {issue.year}, "
    tail += f"p. {pages}." if "–" not in pages and pages != PLACEHOLDER_PAGES else f"pp. {pages}."
    if article.doi:
        tail += f" https://doi.org/{article.doi}."
    pieces.append((tail, False))
    return pieces


def apa(article: Article, journal: JournalSettings, issue: IssueSettings) -> Pieces:
    names = [_initials(a.name) for a in article.authors if a.name.strip()]
    if not names:
        authors = ""
    elif len(names) == 1:
        authors = names[0]
    elif len(names) <= 20:
        authors = ", ".join(names[:-1]) + ", & " + names[-1]
    else:
        authors = ", ".join(names[:19]) + ", … " + names[-1]
    pieces: Pieces = []
    title = _title(article)
    end = "" if title.endswith(("?", "!")) else "."
    if authors:
        pieces.append((f"{authors.rstrip('.')}. ({issue.year}). {title}{end} ", False))
    else:
        pieces.append((f"{title}{end} ({issue.year}). ", False))
    pieces.append((journal.title, True))
    pieces.append((", ", False))
    pieces.append((str(issue.volume), True))
    tail = f"({issue.number}), {_pages(article)}."
    if article.doi:
        tail += f" https://doi.org/{article.doi}"
    pieces.append((tail, False))
    return pieces


def as_text(pieces: Pieces) -> str:
    return "".join(text for text, _italic in pieces)
