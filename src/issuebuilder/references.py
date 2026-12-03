"""Online reference lookup and MLA 9 / APA 7 reference-list formatting.

Online matches are evidence of indexed metadata, not a guarantee that every
field in the submitted citation is correct. Editors approve each match before
it replaces the submitted reference.
"""
from __future__ import annotations

import re
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher

DOI = re.compile(r"\b10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.I)
YEAR = re.compile(r"\b(?:1[5-9]\d{2}|20\d{2}|21\d{2})\b")


def _get_json(url: str, timeout: float = 12) -> dict:
    request = urllib.request.Request(url, headers={
        "Accept": "application/json",
        "User-Agent": "JournalIssueBuilder/0.9 (bibliographic metadata lookup)",
    })
    with urllib.request.urlopen(request, timeout=timeout) as response:
        import json
        return json.loads(response.read().decode("utf-8", errors="replace"))


def _norm(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").casefold()).strip()


def _tokens(value: str) -> set[str]:
    return {token for token in _norm(value).split() if len(token) > 2}


def _authors_crossref(items: list[dict]) -> list[str]:
    result = []
    for item in items or []:
        name = " ".join(x for x in (item.get("given", ""), item.get("family", "")) if x).strip()
        if name:
            result.append(name)
    return result


def _crossref_candidate(item: dict) -> dict:
    title = (item.get("title") or [""])[0]
    container = (item.get("container-title") or [""])[0]
    issued = item.get("issued", {}).get("date-parts", [[None]])
    year = str(issued[0][0]) if issued and issued[0] and issued[0][0] else ""
    return {
        "provider": "Crossref", "type": item.get("type", ""), "title": title,
        "subtitle": (item.get("subtitle") or [""])[0], "authors": _authors_crossref(item.get("author", [])),
        "editors": _authors_crossref(item.get("editor", [])), "container": container,
        "publisher": item.get("publisher", ""), "year": year,
        "volume": item.get("volume", ""), "issue": item.get("issue", ""),
        "pages": item.get("page", ""), "edition": (item.get("edition") or ""),
        "doi": item.get("DOI", ""), "url": item.get("URL", ""),
    }


def _google_candidate(item: dict) -> dict:
    info = item.get("volumeInfo", {})
    return {
        "provider": "Google Books", "type": "book", "title": info.get("title", ""),
        "subtitle": info.get("subtitle", ""), "authors": info.get("authors", []), "editors": [],
        "container": "", "publisher": info.get("publisher", ""),
        "year": (info.get("publishedDate", "") or "")[:4], "volume": "", "issue": "",
        "pages": "", "edition": "", "doi": "", "url": info.get("canonicalVolumeLink", "") or info.get("infoLink", ""),
    }


def _openalex_candidate(item: dict) -> dict:
    location = item.get("primary_location") or {}
    source = location.get("source") or {}
    biblio = item.get("biblio") or {}
    authors = []
    for authorship in item.get("authorships", []):
        name = (authorship.get("author") or {}).get("display_name", "")
        if name:
            authors.append(name)
    raw_type = (item.get("type") or "").casefold()
    mapped_type = "journal-article" if raw_type == "article" else raw_type
    doi = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", item.get("doi") or "", flags=re.I)
    pages = "-".join(x for x in (biblio.get("first_page", ""), biblio.get("last_page", "")) if x)
    work_id = item.get("id", "")
    return {
        "provider": "OpenAlex", "type": mapped_type, "title": item.get("display_name", ""),
        "subtitle": "", "authors": authors, "editors": [],
        "container": source.get("display_name", ""),
        "publisher": source.get("host_organization_name", ""),
        "year": str(item.get("publication_year") or ""), "volume": biblio.get("volume", ""),
        "issue": biblio.get("issue", ""), "pages": pages, "edition": "", "doi": doi,
        "url": location.get("landing_page_url") or ("https://doi.org/" + doi if doi else work_id),
    }


def _score(citation: str, candidate: dict) -> float:
    ref = _norm(citation)
    title = _norm(candidate.get("title", ""))
    title_tokens = _tokens(title)
    if not title_tokens:
        return 0.0
    ref_tokens = _tokens(ref)
    overlap = len(title_tokens & ref_tokens) / len(title_tokens)
    ratio = SequenceMatcher(None, title, ref).ratio()
    title_score = max(overlap, ratio)
    authors = candidate.get("authors", [])
    if authors:
        surnames = [_tokens(name.split()[-1]) for name in authors[:2] if name.split()]
        author_score = sum(1 for parts in surnames if parts & ref_tokens) / max(1, len(surnames))
    else:
        author_score = 0.35
    year = candidate.get("year", "")
    year_score = 1.0 if year and year in citation else 0.0
    return min(1.0, 0.72 * title_score + 0.20 * author_score + 0.08 * year_score)


def _author_text(authors: list[str]) -> str:
    clean = [re.sub(r"\s+", " ", str(a)).strip().rstrip(".,") for a in authors if str(a).strip()]
    if not clean:
        return ""
    if len(clean) == 1:
        if "," in clean[0]:
            return clean[0]
        parts = clean[0].rsplit(" ", 1)
        return f"{parts[-1]}, {parts[0]}" if len(parts) == 2 else clean[0]
    first = clean[0]
    if "," not in first:
        parts = first.rsplit(" ", 1)
        first = f"{parts[-1]}, {parts[0]}" if len(parts) == 2 else first
    if len(clean) > 2:
        return first + ", et al."
    return first + ", and " + clean[1]


def format_mla(candidate: dict) -> tuple[str, list[str]]:
    """Return an MLA 9 Works Cited string and title/container italics terms."""
    authors = _author_text(candidate.get("authors", []))
    title = (candidate.get("title", "") or "").strip().rstrip("., ")
    subtitle = (candidate.get("subtitle", "") or "").strip().rstrip("., ")
    if subtitle:
        title = f"{title}: {subtitle}"
    year = str(candidate.get("year", "") or "")
    doi = candidate.get("doi", "")
    url = "https://doi.org/" + doi if doi else candidate.get("url", "")
    provider_type = (candidate.get("type", "") or "").casefold()
    container = (candidate.get("container", "") or "").strip().rstrip("., ")
    italics: list[str] = []
    author_part = authors.rstrip(".") + ". " if authors else ""

    if "book-chapter" in provider_type or (container and "book" in provider_type):
        text = f'{author_part}“{title}.”'
        if container:
            text += f" {container}."
            italics.append(container)
        if candidate.get("editors"):
            text += " Edited by " + _author_text(candidate["editors"]) + ","
        publisher = candidate.get("publisher", "")
        if publisher:
            text += f" {publisher},"
        if year:
            text += f" {year},"
        if candidate.get("pages"):
            text += f" pp. {candidate['pages']},"
        text = text.rstrip(",") + "."
        if container:
            # The book title is the MLA italicized container.
            pass
    elif "journal-article" in provider_type or "proceedings" in provider_type or "posted-content" in provider_type:
        text = f'{author_part}“{title}.”'
        if container:
            text += f" {container},"
            italics.append(container)
        if candidate.get("volume"):
            text += f" vol. {candidate['volume']},"
        if candidate.get("issue"):
            text += f" no. {candidate['issue']},"
        if year:
            text += f" {year},"
        if candidate.get("pages"):
            text += f" pp. {candidate['pages']},"
        text = text.rstrip(",") + "."
    else:
        text = f"{author_part}{title}."
        italics.append(title)
        if candidate.get("edition"):
            text += f" {candidate['edition']} ed."
        publisher = candidate.get("publisher", "")
        if publisher:
            text += f" {publisher},"
        if year:
            text += f" {year},"
        text = text.rstrip(",") + "."

    if url:
        text += f" {url}."
    return re.sub(r"\s+", " ", text).strip(), italics


STYLES = {"mla9": "MLA 9", "apa7": "APA 7"}


def _apa_name(name: str) -> str:
    """'Priya K. Nair' -> 'Nair, P. K.'; 'Nair, Priya' -> 'Nair, P.'"""
    name = re.sub(r"\s+", " ", name).strip().rstrip(".,")
    if not name:
        return ""
    if "," in name:
        surname, given = [part.strip() for part in name.split(",", 1)]
    else:
        parts = name.split(" ")
        surname, given = parts[-1], " ".join(parts[:-1])
    initials = " ".join(f"{g[0]}." for g in re.split(r"[\s.]+", given) if g and g[0].isalpha())
    return f"{surname}, {initials}".strip().rstrip(",")


def _apa_authors(authors: list[str]) -> str:
    names = [_apa_name(a) for a in authors if str(a).strip()]
    names = [n for n in names if n]
    if not names:
        return ""
    if len(names) == 1:
        return names[0]
    if len(names) <= 20:
        return ", ".join(names[:-1]) + ", & " + names[-1]
    return ", ".join(names[:19]) + ", . . . " + names[-1]


def _sentence_case(title: str) -> str:
    """APA titles of articles and books are in sentence case (proper nouns stay)."""
    words = title.split(" ")
    out = []
    after_colon = True
    for word in words:
        bare = word.strip("“”\"'([")
        if after_colon or not bare:
            out.append(word)
        elif bare.isupper() and len(bare) > 1:
            out.append(word)            # acronyms stay
        elif bare[:1].isupper() and bare[1:].islower():
            out.append(word[: len(word) - len(word.lstrip("“”\"'(["))] + word.lstrip("“”\"'([")[:1].lower()
                       + word.lstrip("“”\"'([")[1:])
        else:
            out.append(word)
        after_colon = word.endswith(":")
    return " ".join(out)


def format_apa(candidate: dict) -> tuple[str, list[str]]:
    """Return an APA 7 reference-list entry and the terms to set in italics."""
    authors = _apa_authors(candidate.get("authors", []))
    title = (candidate.get("title", "") or "").strip().rstrip("., ")
    subtitle = (candidate.get("subtitle", "") or "").strip().rstrip("., ")
    if subtitle:
        title = f"{title}: {subtitle}"
    title = _sentence_case(title)
    year = str(candidate.get("year", "") or "") or "n.d."
    doi = candidate.get("doi", "")
    url = "https://doi.org/" + doi if doi else candidate.get("url", "")
    kind = (candidate.get("type", "") or "").casefold()
    container = (candidate.get("container", "") or "").strip().rstrip("., ")
    italics: list[str] = []
    lead = f"{authors} ({year})." if authors else f"{title}. ({year})."

    if "journal-article" in kind or "proceedings" in kind or "posted-content" in kind:
        text = f"{lead} {title}." if authors else lead
        if container:
            volume = str(candidate.get("volume", "") or "")
            text += f" {container}"
            italics.append(container)
            if volume:
                text += f", {volume}"
                italics.append(f"{container}, {volume}")
            if candidate.get("issue"):
                text += f"({candidate['issue']})"
            if candidate.get("pages"):
                text += f", {str(candidate['pages']).replace('-', '–')}"
            text += "."
    elif "book-chapter" in kind or (container and "book" in kind):
        text = f"{lead} {title}." if authors else lead
        text += " In "
        if candidate.get("editors"):
            eds = candidate["editors"]
            names = [_apa_name(e) for e in eds]
            flipped = [f"{n.split(', ')[1]} {n.split(', ')[0]}" if ", " in n else n for n in names]
            text += ", ".join(flipped) + (" (Eds.), " if len(eds) > 1 else " (Ed.), ")
        if container:
            text += container
            italics.append(container)
        if candidate.get("pages"):
            text += f" (pp. {str(candidate['pages']).replace('-', '–')})"
        text += "."
        if candidate.get("publisher"):
            text += f" {candidate['publisher']}."
    else:
        text = f"{authors} ({year}). {title}" if authors else f"{title}. ({year})"
        italics.append(title)
        if candidate.get("edition"):
            text += f" ({candidate['edition']} ed.)"
        text += "."
        if candidate.get("publisher"):
            text += f" {candidate['publisher']}."
    if url:
        text += f" {url}"
    return re.sub(r"\s+", " ", text).strip(), italics


def format_reference(candidate: dict, style: str) -> tuple[str, list[str]]:
    return format_apa(candidate) if style == "apa7" else format_mla(candidate)


def parse_reference(citation: str) -> dict:
    """Best-effort reading of a reference typed in any common style, without the internet.

    Used when no online record is found. The result is always marked for the
    editor to check.
    """
    text = re.sub(r"\s+", " ", citation).strip()
    doi_match = DOI.search(text)
    doi = doi_match.group(0).rstrip(".,;)") if doi_match else ""
    if doi_match:
        text = (text[:doi_match.start()] + text[doi_match.end():]).replace("https://doi.org/", "").strip(" .")
    url_match = re.search(r"https?://\S+", text)
    url = url_match.group(0).rstrip(".,;") if url_match else ""
    if url_match:
        text = (text[:url_match.start()] + text[url_match.end():]).strip(" .")
    year_match = YEAR.search(text)
    year = year_match.group(0) if year_match else ""

    quoted = re.search(r"[“\"]([^”\"]+)[”\"]", text)
    authors_part, rest = "", text
    paren_year = re.search(r"\(\s*(\d{4}|n\.d\.)[a-z]?\s*\)\.?", text)
    dotted_year = re.match(r"^(.{2,160}?)\.?\s+((?:1[5-9]|20|21)\d{2})[a-z]?\.\s+", text)
    if paren_year:                       # APA-like: Authors (2020). Title. Container...
        authors_part, rest = text[:paren_year.start()], text[paren_year.end():]
    elif dotted_year:                     # Author-date: Authors. 2004. Title. Publisher.
        authors_part, rest = dotted_year.group(1), text[dotted_year.end():]
    elif quoted:                          # MLA-like: Authors. "Title." Container...
        authors_part, rest = text[:quoted.start()], text[quoted.start():]
    else:
        m = re.match(r"^(.+?\.)\s+(?=[A-Z“\"])", text)
        if m and len(m.group(1).split()) <= 12:
            authors_part, rest = m.group(1), text[m.end():]
    authors = _split_authors(authors_part)

    if quoted:
        title = quoted.group(1).strip().rstrip(".,")
        after = text[quoted.end():].strip(" .,")
    else:
        pieces = [p.strip() for p in re.split(r"(?<=[.?!])\s+", rest.strip()) if p.strip()]
        title = pieces[0].rstrip(".") if pieces else rest
        after = " ".join(pieces[1:])
    volume = (re.search(r"\bvol\.?\s*(\d+)", after, re.I) or re.search(r",\s*(\d+)\s*\(", after))
    issue = (re.search(r"\bno\.?\s*(\d+)", after, re.I) or re.search(r"\d+\s*\((\d+)\)", after))
    pages = re.search(r"(?:pp?\.\s*)?(\d+)\s*[-–]\s*(\d+)", after)
    container = re.split(r",|\bvol\.|\(|\d{4}", after, maxsplit=1)[0].strip(" .") if after else ""
    is_article = bool(volume or issue or (pages and container))
    publisher = ""
    if not is_article:
        container = ""
        publisher = re.sub(r"\b(19|20)\d{2}\b", "", after).strip(" .,;:")
    return {"provider": "Offline reading", "type": "journal-article" if is_article else "book",
            "title": title, "subtitle": "", "authors": authors, "editors": [], "container": container,
            "publisher": publisher, "year": year, "volume": volume.group(1) if volume else "",
            "issue": issue.group(1) if issue else "",
            "pages": f"{pages.group(1)}-{pages.group(2)}" if pages else "",
            "edition": "", "doi": doi, "url": url}


def _split_authors(part: str) -> list[str]:
    part = part.strip()
    if part.endswith(".") and not re.search(r"\b[A-Z]\.$", part):
        part = part[:-1]          # a closing full stop, but keep the dot of a final initial
    if not part:
        return []
    part = re.sub(r"\bet al\.?", "", part).strip(" ,")
    pieces = [p.strip() for p in re.split(r"\s*(?:,\s*&|&|\band\b|;)\s*", part) if p.strip()]
    authors: list[str] = []
    for piece in pieces:
        # "Nair, P. K., Menon, R." -> pairs of surname and initials
        bits = [b.strip() for b in piece.split(",") if b.strip()]
        k = 0
        while k < len(bits):
            if k + 1 < len(bits) and re.fullmatch(r"(?:[A-Z]\.?\s*-?)+|[A-Z][a-z]+(?:\s[A-Z]\.?)*", bits[k + 1]):
                authors.append(f"{bits[k + 1]} {bits[k]}".strip())
                k += 2
            else:
                authors.append(bits[k])
                k += 1
    return authors


IN_TEXT = re.compile(r"\(([^()]{2,120}?)\)")


def in_text_mismatches(text: str, style: str) -> list[str]:
    """Parenthetical citations that look like the other style.

    APA 7: (Nair, 2020) or (Nair, 2020, p. 12). MLA 9: (Nair 12) or (Nair).
    """
    found = []
    for m in IN_TEXT.finditer(text or ""):
        inside = m.group(1).strip()
        if not re.match(r"^[A-Z][\w'’\-]+", inside):
            continue
        apa_like = bool(re.search(r",\s*(?:\d{4}[a-z]?|n\.d\.)\b", inside))
        mla_like = bool(re.fullmatch(r"[A-Z][\w'’\-]+(?:\s(?:and|et al\.)\s?[A-Z]?[\w'’\-]*)?\s\d+(?:[-–]\d+)?", inside))
        if style == "apa7" and mla_like:
            found.append(m.group(0))
        elif style == "mla9" and apa_like:
            found.append(m.group(0))
    return found


def check_reference(citation: str, style: str = "mla9") -> dict:
    """Search Crossref, OpenAlex and Google Books; return the best metadata candidate."""
    citation = citation.strip()
    if not citation:
        return {"status": "empty", "provider": "", "match": "", "url": "", "score": 0.0}
    candidates: list[dict] = []
    errors = []
    doi_match = DOI.search(citation)
    try:
        if doi_match:
            doi = doi_match.group(0).rstrip(".,;)")
            encoded = urllib.parse.quote(doi, safe="/")
            item = _get_json(f"https://api.crossref.org/works/{encoded}").get("message", {})
            candidates.append(_crossref_candidate(item))
        else:
            query = urllib.parse.urlencode({"query.bibliographic": citation, "rows": 5})
            items = _get_json("https://api.crossref.org/works?" + query).get("message", {}).get("items", [])
            candidates.extend(_crossref_candidate(item) for item in items)
    except (OSError, ValueError, urllib.error.URLError) as error:
        errors.append(f"Crossref: {error}")

    # Crossref is not comprehensive. Use OpenAlex as a journal and scholarly
    # work fallback whenever Crossref has no close bibliographic match.
    if not candidates or max(_score(citation, item) for item in candidates) < 0.78:
        try:
            search_text = DOI.sub(" ", citation) if doi_match else citation
            query = urllib.parse.urlencode({"search": search_text, "per_page": 5})
            items = _get_json("https://api.openalex.org/works?" + query).get("results", [])
            candidates.extend(_openalex_candidate(item) for item in items)
        except (OSError, ValueError, urllib.error.URLError) as error:
            errors.append(f"OpenAlex: {error}")

    # Book lookup supplements scholarly indexes, whose book coverage varies.
    if not candidates or max(_score(citation, item) for item in candidates) < 0.78:
        try:
            search_text = DOI.sub(" ", citation) if doi_match else citation
            query = urllib.parse.urlencode({"q": search_text, "maxResults": 5, "printType": "books"})
            items = _get_json("https://www.googleapis.com/books/v1/volumes?" + query).get("items", [])
            candidates.extend(_google_candidate(item) for item in items)
        except (OSError, ValueError, urllib.error.URLError) as error:
            errors.append(f"Google Books: {error}")

    ranked = sorted((( _score(citation, candidate), candidate) for candidate in candidates),
                    key=lambda pair: pair[0], reverse=True)
    if not ranked or ranked[0][0] < 0.5:
        # No usable online record: format from the parts that can be read, for the editor to check.
        candidate = parse_reference(citation)
        formatted, italic_terms = format_reference(candidate, style)
        return {"status": "Please check (no online record; formatted from the text)",
                "provider": candidate["provider"], "match": candidate.get("title", ""), "url": candidate.get("url", ""),
                "score": 0.0, "formatted": formatted, "italic_terms": italic_terms, "candidate": candidate,
                "detail": "; ".join(errors)}
    score, candidate = ranked[0]
    if doi_match and candidate.get("doi", "").casefold() == doi_match.group(0).rstrip(".,;)").casefold():
        score = max(score, 0.5)
        status = "DOI record found" if score >= 0.78 else "DOI found; check title and authors"
    elif score >= 0.78:
        status = "Close metadata match"
    elif score >= 0.5:
        status = "Possible match"
    else:
        status = "Weak match"
    formatted, italic_terms = format_reference(candidate, style)
    return {"status": status, "provider": candidate["provider"],
            "match": candidate.get("title", ""), "url": candidate.get("url", ""),
            "score": round(score, 3), "formatted": formatted, "italic_terms": italic_terms,
            "candidate": candidate, "detail": "; ".join(errors)}
