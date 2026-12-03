"""Fill article and author details from a DOI (Crossref, DataCite/Zenodo) or an
ORCID iD, when the computer is online. Nothing is changed without the editor
seeing the result first; offline, the lookups simply report that.
"""

from __future__ import annotations

import html
import re
import urllib.error
import urllib.parse

from .references import _get_json

ORCID = re.compile(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dX])", re.I)
DOI = re.compile(r"(10\.\d{4,9}/\S+)", re.I)


class LookupError(RuntimeError):
    pass


def _clean(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    return re.sub(r"\s+", " ", html.unescape(text)).strip()


def from_doi(value: str) -> dict:
    """{'title','subtitle','authors':[{name,orcid,affiliation}],'abstract','keywords','doi','published'}."""
    match = DOI.search(value or "")
    if not match:
        raise LookupError("That does not look like a DOI (it starts with 10.).")
    doi = match.group(1).rstrip(".")
    encoded = urllib.parse.quote(doi, safe="")
    try:
        item = _get_json(f"https://api.crossref.org/works/{encoded}").get("message", {})
        return _from_crossref(item, doi)
    except urllib.error.HTTPError as problem:
        if problem.code != 404:
            raise LookupError(f"Crossref answered {problem.code}.") from problem
    except (urllib.error.URLError, TimeoutError, OSError) as problem:
        raise LookupError("No internet connection (or the lookup service did not answer).") from problem
    try:   # Zenodo and many repositories register DOIs with DataCite, not Crossref.
        data = _get_json(f"https://api.datacite.org/dois/{encoded}").get("data", {}).get("attributes", {})
        return _from_datacite(data, doi)
    except urllib.error.HTTPError as problem:
        raise LookupError("No record was found for that DOI.") from problem
    except (urllib.error.URLError, TimeoutError, OSError) as problem:
        raise LookupError("No internet connection (or the lookup service did not answer).") from problem


def _from_crossref(item: dict, doi: str) -> dict:
    authors = []
    for person in item.get("author", []) or []:
        name = " ".join(x for x in (person.get("given", ""), person.get("family", "")) if x).strip()
        orcid = ORCID.search(person.get("ORCID", "") or "")
        affiliation = "; ".join(a.get("name", "") for a in person.get("affiliation", []) or [] if a.get("name"))
        authors.append({"name": name or person.get("name", ""), "orcid": orcid.group(1) if orcid else "",
                        "affiliation": affiliation})
    parts = (item.get("published") or item.get("issued") or {}).get("date-parts", [[]])[0]
    published = "-".join(f"{p:02d}" if i else str(p) for i, p in enumerate(parts)) if parts else ""
    return {
        "title": _clean((item.get("title") or [""])[0]),
        "subtitle": _clean((item.get("subtitle") or [""])[0]) if item.get("subtitle") else "",
        "authors": authors,
        "abstract": re.sub(r"^\s*abstract\s*", "", _clean(item.get("abstract", "")), flags=re.I),
        "keywords": [k for k in item.get("subject", []) or []],
        "doi": doi,
        "published": published if len(published) == 10 else "",
    }


def _from_datacite(data: dict, doi: str) -> dict:
    authors = []
    for person in data.get("creators", []) or []:
        given, family = person.get("givenName", ""), person.get("familyName", "")
        name = f"{given} {family}".strip() or person.get("name", "")
        if "," in name and not given:
            family, _, given = name.partition(",")
            name = f"{given.strip()} {family.strip()}".strip()
        orcid = ""
        for ident in person.get("nameIdentifiers", []) or []:
            found = ORCID.search(ident.get("nameIdentifier", "") or "")
            if found:
                orcid = found.group(1)
        affiliation = "; ".join((a.get("name") if isinstance(a, dict) else str(a))
                                for a in person.get("affiliation", []) or [])
        authors.append({"name": name, "orcid": orcid, "affiliation": affiliation})
    abstract = next((d.get("description", "") for d in data.get("descriptions", []) or []
                     if d.get("descriptionType") == "Abstract"), "")
    published = next((d.get("date", "") for d in data.get("dates", []) or [] if d.get("dateType") == "Issued"), "")
    return {
        "title": _clean((data.get("titles") or [{}])[0].get("title", "")),
        "subtitle": "",
        "authors": authors,
        "abstract": _clean(abstract),
        "keywords": [s.get("subject", "") for s in data.get("subjects", []) or [] if s.get("subject")],
        "doi": doi,
        "published": published[:10] if re.fullmatch(r"\d{4}-\d{2}-\d{2}.*", published or "") else "",
    }


def from_orcid(value: str) -> dict:
    """{'name','orcid','affiliation','email'} from the public ORCID record."""
    match = ORCID.search(value or "")
    if not match:
        raise LookupError("That does not look like an ORCID iD (0000-0000-0000-0000).")
    orcid = match.group(1).upper()
    try:
        record = _get_json(f"https://pub.orcid.org/v3.0/{orcid}/record")
    except urllib.error.HTTPError as problem:
        raise LookupError("No public ORCID record was found for that iD.") from problem
    except (urllib.error.URLError, TimeoutError, OSError) as problem:
        raise LookupError("No internet connection (or ORCID did not answer).") from problem
    person = record.get("person", {}) or {}
    name_part = person.get("name") or {}
    given = ((name_part.get("given-names") or {}).get("value") or "").strip()
    family = ((name_part.get("family-name") or {}).get("value") or "").strip()
    credit = ((name_part.get("credit-name") or {}).get("value") or "").strip()
    emails = [e.get("email", "") for e in ((person.get("emails") or {}).get("email") or []) if e.get("email")]
    affiliation = ""
    groups = (((record.get("activities-summary") or {}).get("employments") or {}).get("affiliation-group") or [])
    for group in groups:
        for summary in group.get("summaries", []) or []:
            employment = summary.get("employment-summary") or {}
            if employment.get("end-date"):
                continue
            organisation = (employment.get("organization") or {}).get("name", "")
            department = employment.get("department-name") or ""
            affiliation = ", ".join(x for x in (department, organisation) if x)
            break
        if affiliation:
            break
    return {"name": credit or f"{given} {family}".strip(), "orcid": orcid, "affiliation": affiliation,
            "email": emails[0] if emails else ""}
