"""Fixed headings and labels the program prints, in English and (typed by the
journal itself) in Malayalam.

The program suggests Malayalam wording (ML_DEFAULTS); the editors correct it in
the table on the Journal screen. A line the editors clear prints in English; a
key the journal has never saved uses the suggestion. An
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
ML_DEFAULTS: dict[str, str] = {
    "contents": "ഉള്ളടക്കം",
    "editorial_board": "പത്രാധിപസമിതി",
    "editor_in_chief": "മുഖ്യപത്രാധിപർ",
    "editors": "പത്രാധിപന്മാർ",
    "members": "അംഗങ്ങൾ",
    "in_this_issue": "ഈ ലക്കത്തിൽ",
    "about_journal": "ജേണലിനെക്കുറിച്ച്",
    "aims_scope": "ലക്ഷ്യവും പരിധിയും",
    "notes_for_authors": "ലേഖകർക്കുള്ള നിർദ്ദേശങ്ങൾ",
    "volume": "വാല്യം",
    "issue": "ലക്കം",
    "author_index": "ലേഖകസൂചിക",
    "publisher": "പ്രസാധകർ",
    "contact": "ബന്ധപ്പെടാൻ",
    "peer_review": "വിദഗ്ധ പരിശോധന",
    "copyright": "പകർപ്പവകാശം",
    "licence": "ലൈസൻസ്",
    "how_to_cite": "ഈ പ്രബന്ധം ഉദ്ധരിക്കേണ്ട വിധം",
    "received": "ലഭിച്ചത്",
    "accepted": "സ്വീകരിച്ചത്",
    "published": "പ്രസിദ്ധീകരിച്ചത്",
    "january": "ജനുവരി", "february": "ഫെബ്രുവരി", "march": "മാർച്ച്", "april": "ഏപ്രിൽ", "may": "മേയ്",
    "june": "ജൂൺ", "july": "ജൂലൈ", "august": "ഓഗസ്റ്റ്", "september": "സെപ്റ്റംബർ", "october": "ഒക്ടോബർ",
    "november": "നവംബർ", "december": "ഡിസംബർ",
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


def malayalam(key: str, journal=None) -> str:
    """The journal's Malayalam wording for key: what the editors saved (an empty line means English),
    or the suggested wording when the journal has never saved that line."""
    own = getattr(journal, "labels_ml", None) or {}
    if key in own:
        return (own.get(key) or "").strip()
    return ML_DEFAULTS.get(key, "")


def english(key: str, journal=None) -> str:
    own = {"contents": getattr(journal, "contents_heading", ""),
           "editorial_board": getattr(journal, "editorial_heading", "")}.get(key, "")
    return own or LABELS.get(key, key)


def label(key: str, journal=None, issue=None) -> str:
    """The wording to print for key in this issue."""
    fixed = getattr(journal, "label_overrides", None) or {}      # a book's own words (books/press.py)
    if key in fixed:
        return fixed[key]
    base = english(key, journal)
    ml = malayalam(key, journal)
    lang = issue_language(issue) if issue is not None else "en"
    if not ml or lang == "en":
        return base
    if lang == "ml":
        return ml
    return f"{base} / {ml}" if key in HEADINGS else base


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

    is_ml = language(article) == "mal"
    keys = ("how_to_cite", "received", "accepted", "published")
    return {k: (malayalam(k, journal) if is_ml else "") or english(k, journal) for k in keys}
