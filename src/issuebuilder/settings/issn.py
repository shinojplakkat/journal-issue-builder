"""ISSN: format and check digit (ISO 3297), the printed labels, and the portal link.

An ISSN has eight characters, 1234-567X: seven digits and a check character
worked out from them (weights 8 down to 2, modulus 11; 10 is written X). The
number itself has no letters other than that X; "p-ISSN" and "e-ISSN" are only
the labels printed in front of the print and online numbers.
"""

from __future__ import annotations

import re

PORTAL = "https://portal.issn.org/resource/ISSN/{}"
LABELS = {"p": ("p-ISSN", "e-ISSN"), "words": ("Print ISSN", "Online ISSN"),
          "brackets": ("ISSN (Print)", "ISSN (Online)")}


def normalise(text: str) -> str:
    """'issn 12345679' / '1234 5679' → '1234-5679'; anything else returned stripped."""
    raw = re.sub(r"(?i)^\s*[pe]?-?\s*issn[:\s]*", "", text or "").strip()
    compact = re.sub(r"[\s\-‐–]", "", raw).upper()
    if re.fullmatch(r"\d{7}[\dX]", compact):
        return f"{compact[:4]}-{compact[4:]}"
    return raw


def check_digit(first_seven: str) -> str:
    total = sum(int(d) * w for d, w in zip(first_seven, range(8, 1, -1)))
    value = (11 - total % 11) % 11
    return "X" if value == 10 else str(value)


def problem(text: str) -> str:
    """'' when the ISSN is valid (or empty), else a short explanation."""
    if not (text or "").strip():
        return ""
    value = normalise(text)
    if not re.fullmatch(r"\d{4}-\d{3}[\dX]", value):
        return "An ISSN has the form 1234-567X: eight characters, the last a digit or X."
    expected = check_digit(value.replace("-", "")[:7])
    if value[-1] != expected:
        return (f"The last character should be {expected} for the first seven digits — please check the "
                "number against the ISSN letter or the ISSN Portal.")
    return ""


def portal_url(text: str) -> str:
    return PORTAL.format(normalise(text))


def issn_line(journal) -> str:
    """'p-ISSN 1234-5679   e-ISSN 2345-6789' with the journal's chosen labels."""
    if getattr(journal, "identifier_line", None) is not None:
        return journal.identifier_line               # a book's ISBN (books/press.py)
    print_label, online_label = LABELS.get(getattr(journal, "issn_labels", "p"), LABELS["p"])
    parts = [f"{print_label} {normalise(journal.print_issn)}" if journal.print_issn and
             journal.print_issn != "0000-0000" else "",
             f"{online_label} {normalise(journal.e_issn)}" if journal.e_issn else ""]
    return "   ".join(p for p in parts if p)


def address_problem(kind: str, text: str) -> str:
    """Light checks for a web address or an e-mail address ('' when it looks right)."""
    value = (text or "").strip()
    if not value:
        return ""
    if kind == "email":
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[A-Za-z]{2,}", value):
            return "This does not look like an e-mail address (name@place.ac.in)."
        domain = value.rsplit("@", 1)[1]
    else:
        domain = re.sub(r"^https?://", "", value, flags=re.I).split("/")[0]
        if not re.fullmatch(r"[A-Za-z0-9.-]+\.[A-Za-z]{2,}", domain):
            return "This does not look like a web address (www.place.ac.in)."
    ending = domain.lower().rsplit(".", 2)
    if len(ending) >= 2 and ending[-2] == "ac" and ending[-1] not in {"in", "uk", "jp", "nz", "za", "il", "kr",
                                                                       "th", "id", "lk", "bd", "ke", "at",
                                                                       "ug", "tz", "cn", "ir", "rs", "be"}:
        return f"'.ac.{ending[-1]}' is unusual — did you mean '.ac.in'?"
    return ""
