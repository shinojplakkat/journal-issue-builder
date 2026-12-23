"""Fixed headings and labels the program prints, in English and (typed by the
journal itself) in Malayalam.

The Malayalam wording is never supplied by the program: the editors type it in
the table on the Journal screen. A line left empty prints in English. An
issue's language (All English, All Malayalam, Mixed, or Automatic from its
articles) decides which wording is used; a Mixed issue shows headings in both
when the Malayalam is filled in.
"""

from __future__ import annotations

LABELS: dict[str, str] = {
    "contents": "Contents",
    "editorial_board": "Editorial Board",
    "editor_in_chief": "Editor-in-Chief",
    "editors": "Editors",
    "members": "Members",
    "in_this_issue": "In this issue",
    "about_journal": "About the journal",
    "aims_scope": "Aims and Scope",
    "notes_for_authors": "Notes for Authors",
    "volume": "Volume",
    "issue": "Issue",
    "author_index": "Author Index",
    "publisher": "Publisher",
    "contact": "Contact",
    "peer_review": "Peer review",
    "copyright": "Copyright",
    "licence": "Licence",
    "how_to_cite": "How to cite this article",
    "received": "Received",
    "accepted": "Accepted",
    "published": "Published",
    "january": "January", "february": "February", "march": "March", "april": "April", "may": "May",
    "june": "June", "july": "July", "august": "August", "september": "September", "october": "October",
    "november": "November", "december": "December",
}
HEADINGS = {"contents", "editorial_board", "in_this_issue", "about_journal", "aims_scope", "notes_for_authors",
            "how_to_cite", "author_index"}
LANGUAGES = {"en": "English", "ml": "Malayalam", "bilingual": "Bilingual (English and Malayalam)"}
ISSUE_LANGUAGES = {"auto": "Automatic (from the articles)", "en": "All English", "ml": "All Malayalam",
                   "mixed": "Mixed (English and Malayalam)"}


def issue_language(issue) -> str:
    chosen = getattr(issue, "language", "auto") or "auto"
    if chosen != "auto":
        return chosen
    return getattr(issue, "resolved_language", "en") or "en"


def resolve(articles) -> str:
    """'en', 'ml' or 'mixed' from the articles' own text."""
    from ..outputs.metadata import language

    found = {language(a) for a in articles if getattr(a, "import_status", "ok") == "ok"}
    if found == {"mal"}:
        return "ml"
    return "mixed" if "mal" in found else "en"


def english(key: str, journal=None) -> str:
    own = {"contents": getattr(journal, "contents_heading", ""),
           "editorial_board": getattr(journal, "editorial_heading", "")}.get(key, "")
    return own or LABELS.get(key, key)


def label(key: str, journal=None, issue=None) -> str:
    """The wording to print for key in this issue."""
    base = english(key, journal)
    malayalam = ((getattr(journal, "labels_ml", {}) or {}).get(key) or "").strip()
    lang = issue_language(issue) if issue is not None else "en"
    if not malayalam or lang == "en":
        return base
    if lang == "ml":
        return malayalam
    return f"{base} / {malayalam}" if key in HEADINGS else base


def month(name: str, journal=None, issue=None) -> str:
    key = (name or "").strip().lower()
    return label(key, journal, issue) if key in LABELS else name


def issue_line(journal, issue, separator: str = "  •  ") -> str:
    return separator.join([f"{label('volume', journal, issue)} {issue.volume}",
                           f"{label('issue', journal, issue)} {issue.number}",
                           f"{month(issue.month, journal, issue)} {issue.year}"])


def article_labels(journal, article) -> dict[str, str]:
    """Labels for one article's own first page, in the article's language."""
    from ..outputs.metadata import language

    malayalam = (getattr(journal, "labels_ml", {}) or {})
    is_ml = language(article) == "mal"
    keys = ("how_to_cite", "received", "accepted", "published")
    return {k: ((malayalam.get(k) or "").strip() if is_ml else "") or english(k, journal) for k in keys}
