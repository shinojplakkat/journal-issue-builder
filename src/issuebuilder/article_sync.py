"""Keep an article's details and the text of its working Word copy in step.

An article has two records of its title and authors:

* the details (title, subtitle, author list) typed or corrected on the Issue
  screen, in Submissions or in the details window, used for the contents,
  running heads, How to cite and the register;
* the labelled paragraphs ("blocks") of the working copy of the Word file,
  shown on the Review screen and printed on the article's first page.

A correction in either place is copied to the other. The author's original
file in ``originals/`` is never changed: edited blocks are written only into
the working copy when the pages are made (``word_layout.apply_reviewed_blocks``).
"""

from __future__ import annotations

import re

from .settings.models import Article, Author, Block

FRONT = ("title", "subtitle", "author")


def has_text(article: Article) -> bool:
    """True when the article's text can be corrected (a Word file, or a PDF with extracted text)."""
    return bool(article.blocks) and (article.source_kind == "word" or bool(article.extracted_file))


def _clean(text: str) -> str:
    return " ".join((text or "").split())


def name_key(name: str) -> str:
    """A name without honorifics, dots and spacing, to tell a real change from a different way of writing."""
    text = re.sub(r"^(dr|prof|mr|ms|mrs|smt|sri|shri)\.?\s+", "", _clean(name), flags=re.I)
    text = re.sub(r"^(ഡോ|പ്രൊഫ|ശ്രീമതി|ശ്രീ)\.?\s*", "", text)
    text = re.sub(r"^(डॉ|डा|प्रो|श्रीमती|श्री|आचार्य)\.?\s*", "", text)      # Devanagari honorifics
    return re.sub(r"[\s.]", "", text).lower()


def _blocks(article: Article, label: str) -> list[Block]:
    return [b for b in article.blocks if b.label == label]


def _names(article: Article) -> list[tuple[Block, str]]:
    """(block, name as written in it) for every author name in the author paragraphs."""
    from .analyzer.blocks import split_names

    found = []
    for block in _blocks(article, "author"):
        for name, _markers in split_names(block.text):
            found.append((block, name))
    return found


def from_blocks(article: Article) -> tuple[str, str, list[str]]:
    """Title, subtitle and author names as the labelled paragraphs give them."""
    title = _clean(" ".join(b.text for b in _blocks(article, "title")))
    subtitle = _clean(" ".join(b.text for b in _blocks(article, "subtitle"))).lstrip(":").strip()
    return title, subtitle, [name for _block, name in _names(article)]


def _full(title: str, subtitle: str) -> str:
    return f"{title}: {subtitle}" if title and subtitle else title


def differ(article: Article) -> bool:
    """True when the details and the paragraphs disagree on the title or the authors."""
    if not has_text(article):
        return False
    title, subtitle, names = from_blocks(article)
    mine = [name_key(a.name) for a in article.authors if a.name.strip()]
    return (_full(title, subtitle) != _full(_clean(article.title), _clean(article.subtitle))) or \
        (bool(names) and [name_key(n) for n in names] != mine)


def _set_text(article: Article, label: str, text: str) -> bool:
    """Put text into the paragraphs with this label: the first one takes it, the others are joined to it."""
    blocks = _blocks(article, label)
    if not blocks:
        return False
    first = blocks[0]
    indices = list(first.source_indices or [first.i])
    for other in blocks[1:]:
        for index in (other.source_indices or [other.i]):
            if index not in indices:
                indices.append(index)
        article.blocks.remove(other)
    first.source_indices = indices
    if first.text != text:
        first.text = text
        first.confirmed = True
    return True


def _without_name(text: str, name: str) -> str:
    """Remove one name (and its markers and the joining word or comma) from an author line."""
    pattern = re.escape(name) + r"[\d*†‡§¹²³⁴⁵⁶⁷⁸⁹⁰,]*"
    text = re.sub(r"(,\s*|\s+and\s+|\s*&\s*)?" + pattern, "", text, count=1)
    text = re.sub(r"^\s*(,|and|&)\s*", "", text)
    text = re.sub(r"\s*,\s*(and\s+)", r" \1", text)
    return " ".join(text.split()).strip(" ,")


def details_to_blocks(article: Article) -> bool:
    """Write the corrected title, subtitle and author names into the paragraphs. Returns True if changed."""
    if not has_text(article) or not differ(article):
        return False
    changed = False
    title, subtitle = _clean(article.title), _clean(article.subtitle)
    b_title, b_subtitle, b_names = from_blocks(article)
    if _full(title, subtitle) != _full(b_title, b_subtitle):
        if _blocks(article, "subtitle"):
            changed |= _set_text(article, "title", title)
            changed |= _set_text(article, "subtitle", subtitle)
        else:
            changed |= _set_text(article, "title", _full(title, subtitle))
    wanted = [_clean(a.name) for a in article.authors if a.name.strip()]
    found = _names(article)
    if wanted and [name_key(n) for _b, n in found] != [name_key(w) for w in wanted] and found:
        for k, (block, old) in enumerate(found):
            if k < len(wanted):
                if name_key(old) != name_key(wanted[k]) and old in block.text:
                    block.text = block.text.replace(old, wanted[k], 1)
                    block.confirmed = changed = True
            elif old in block.text:
                block.text = _without_name(block.text, old)
                block.confirmed = changed = True
        if len(wanted) > len(found):
            last = found[-1][0]
            extra = wanted[len(found):]
            joined = ", ".join(extra[:-1] + [extra[-1]]) if len(extra) > 1 else extra[0]
            last.text = f"{last.text.rstrip(' ,')}, {joined}" if last.text.strip() else joined
            last.confirmed = changed = True
    return changed


def blocks_to_details(article: Article) -> bool:
    """Copy the title, subtitle and author names from the paragraphs into the details.

    ORCID, e-mail and affiliation of each author stay (matched by position). Returns True if changed.
    """
    if not has_text(article):
        return False
    before = (article.title, article.subtitle, [a.name for a in article.authors])
    title, subtitle, names = from_blocks(article)
    if title and not subtitle and article.subtitle and title.endswith(": " + _clean(article.subtitle)):
        title, subtitle = title[: -len(_clean(article.subtitle)) - 2], _clean(article.subtitle)
    if title:
        article.title, article.subtitle = title, subtitle
    if names:
        for k, name in enumerate(names):
            if k < len(article.authors):
                article.authors[k].name = name
            else:
                article.authors.append(Author(name=name))
        del article.authors[len(names):]
    return before != (article.title, article.subtitle, [a.name for a in article.authors])
