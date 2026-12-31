"""Splitting a person's name into given names and surname, as Kerala names are written.

"Shinoj P.V." and "Anil Kumar R." put the initials (house name, father's name) last; such names are
cited by the name, with the initials as the given part: "Shinoj, P. V.", "Anil Kumar, R.".
"""

from __future__ import annotations

import re

TITLES = {"dr", "prof", "mr", "mrs", "ms", "shri", "sri", "smt", "rev", "fr", "sr"}
# Dr., Prof., Smt., Sri in Malayalam and Devanagari. A full stop or a space must follow, because many
# names begin with the same letters: ശ്രീജിത്ത്, ശ്രീധരൻ, श्रीनिवास.
INDIC_TITLE = re.compile(r"^(?:ഡോ|പ്രൊഫ|പ്രൊ|ശ്രീമതി|ശ്രീ|डॉ|डा|प्रो|श्रीमती|श्री|आचार्य)(?:\.\s*|\s+)")
INITIAL = re.compile(r"^(?:[^\W\d_]{1,2}\.)+[^\W\d_]?\.?$|^[A-Z]$")


def without_indic_title(name: str) -> str:
    """The name without ഡോ., ശ്രീ, डॉ. and the like at its beginning (also two of them: പ്രൊഫ. ഡോ.)."""
    while True:
        shorter = INDIC_TITLE.sub("", name, count=1)
        if shorter == name or not shorter.strip():
            return name
        name = shorter


def words(name: str) -> list[str]:
    """The words of a name without Dr., Prof., ഡോ., डॉ. and the like."""
    name = without_indic_title(" ".join(name.replace(",", " ").split()))
    return [w for w in name.split() if w.rstrip(".").lower() not in TITLES]


def is_initial(word: str) -> bool:
    """'R.', 'P.V.', 'K', 'കെ.' (one or two letters and full stops)."""
    return bool(INITIAL.match(word))


def given_and_surname(name: str) -> tuple[str, str]:
    """('given names', 'surname')."""
    parts = words(name)
    if not parts:
        return "", name.strip()
    if len(parts) == 1:
        return "", parts[0]
    trailing = []
    while len(parts) > 1 and is_initial(parts[-1]):
        trailing.insert(0, parts.pop())
    if trailing:
        return " ".join(trailing), " ".join(parts)
    return " ".join(parts[:-1]), parts[-1]


def initials(given: str) -> str:
    """'Anil Kumar' -> 'A. K.'; 'P.V.' -> 'P. V.'."""
    letters = [piece for word in given.split() for piece in word.split(".") if piece]
    return " ".join(f"{piece[0].upper()}." for piece in letters)
