"""Publishing and indexing files for an issue, made offline.

* Zenodo upload set: per article, the PDF and a metadata.json in the shape the
  Zenodo upload form / API expects, plus a short note. Upload it on zenodo.org,
  publish, and type the DOI Zenodo gives back into the article's details.
* DOAJ article XML (DOAJ native format) for the DOAJ bulk upload.
* A CSV list of the articles (for the website, registers and indexers).
* RIS and BibTeX citation files for the issue.
* JATS XML (front matter and reference list) per article.

Nothing is sent anywhere: the files are written in the issue's output folder.
"""

from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET

from ..settings.load_save import safe_name
from ..settings.models import Article, IssueSettings, JournalSettings, copyright_statement

MONTHS = {m: i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July", "August", "September",
     "October", "November", "December"], start=1)}
MALAYALAM = re.compile(r"[ഀ-ൿ]")
DEVANAGARI = re.compile(r"[\u0900-\u097F\uA8E0-\uA8FF\u1CD0-\u1CFF]")
LANGUAGE_NAMES = {"mal": "Malayalam", "san": "Sanskrit", "eng": "English"}
LICENCES = {  # text in the journal's licence → Zenodo licence id
    "attribution-noncommercial-noderivatives": "cc-by-nc-nd-4.0",
    "attribution-noncommercial-sharealike": "cc-by-nc-sa-4.0",
    "attribution-noncommercial": "cc-by-nc-4.0",
    "attribution-sharealike": "cc-by-sa-4.0",
    "attribution-noderivatives": "cc-by-nd-4.0",
    "attribution": "cc-by-4.0",
}


# --------------------------------------------------------------------------- helpers

def language(article: Article) -> str:
    """ISO 639-3 code from the article's own text: 'mal' for Malayalam, 'san' for Devanagari
    (the journal's Devanagari articles are Sanskrit), else 'eng'. Sanskrit written in roman letters
    cannot be told from English by its letters, so it counts as 'eng'."""
    text = " ".join([article.title, article.abstract] + [b.text for b in article.blocks[:40]])
    letters = [c for c in text if c.isalpha() or DEVANAGARI.match(c) or MALAYALAM.match(c)]
    if not letters:
        return "eng"
    if sum(1 for c in letters if MALAYALAM.match(c)) / len(letters) > 0.3:
        return "mal"
    if sum(1 for c in letters if DEVANAGARI.match(c)) / len(letters) > 0.3:
        return "san"
    return "eng"


def language_name(article: Article) -> str:
    return LANGUAGE_NAMES.get(language(article), "English")


def iso2(code: str) -> str:
    return {"mal": "ml", "san": "sa", "eng": "en"}.get(code, "en")


def split_name(name: str) -> tuple[str, str]:
    """('Given names', 'Surname'). Titles such as Dr., Prof., ഡോ. and डॉ. are dropped; initials written
    after the name ('Shinoj P.V.') are the given part."""
    from ..settings.names import given_and_surname

    return given_and_surname(name)


def publication_date(article: Article, issue: IssueSettings) -> str:
    published = (article.dates or {}).get("published", "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", published):
        return published
    return f"{issue.year:04d}-{MONTHS.get(issue.month, 1):02d}-01"


def licence_id(journal: JournalSettings) -> str:
    text = re.sub(r"[^a-z]+", "-", journal.licence.lower())
    for words, code in LICENCES.items():
        if words in text:
            return code
    return "cc-by-4.0" if "creative-commons" in text else "other-open"


def references(article: Article) -> list[str]:
    return [b.text.strip() for b in article.blocks if b.label == "references" and b.text.strip()]


def pages(article: Article) -> tuple[str, str]:
    start = "" if article.start_page is None else str(article.start_page)
    end = "" if article.end_page is None else str(article.end_page)
    return start, end


def _bib_escape(text: str) -> str:
    return re.sub(r"([&%$#_{}])", r"\\\1", text)


# --------------------------------------------------------------------------- Zenodo

def zenodo_metadata(article: Article, journal: JournalSettings, issue: IssueSettings) -> dict:
    start, end = pages(article)
    creators = []
    for author in article.authors:
        if not author.name.strip():
            continue
        given, surname = split_name(author.name)
        entry = {"name": f"{surname}, {given}".strip(", ")}
        if author.affiliation:
            entry["affiliation"] = author.affiliation
        if author.orcid:
            entry["orcid"] = author.orcid.rsplit("/", 1)[-1]
        creators.append(entry)
    metadata = {
        "upload_type": "publication",
        "publication_type": "article",
        "title": article.title + (f": {article.subtitle}" if article.subtitle else ""),
        "creators": creators,
        "description": article.abstract or article.title,
        "keywords": [k for k in article.keywords if k],
        "publication_date": publication_date(article, issue),
        "access_right": "open",
        "license": licence_id(journal),
        "language": language(article),
        "journal_title": journal.title,
        "journal_volume": str(issue.volume),
        "journal_issue": str(issue.number),
        "journal_pages": f"{start}-{end}" if start and end and start != end else start,
        "publisher": journal.publisher,
        "references": references(article),
    }
    if article.doi:
        metadata["doi"] = article.doi
    return {k: v for k, v in metadata.items() if v not in ("", [], None)}


ZENODO_NOTE = """Zenodo upload for: {title}

1. Sign in at https://zenodo.org (use the journal's account) and choose "New upload".
2. Upload the PDF in this folder.
3. Under "Digital Object Identifier" choose "Get a DOI now!" (reserve) and copy it.
4. Fill the form from metadata.json (title, authors with ORCID and affiliation,
   description = abstract, keywords, licence, journal title/volume/issue/pages,
   publication date, language).
5. Publish. Then open the article in Journal Issue Builder and type the DOI in
   its details, so the DOI is printed on the article and in the citation files.

The metadata.json file is in the shape the Zenodo API expects, so it can also be
sent with a script if the office uses one later.
"""


def zenodo_sets(articles: list[Article], journal: JournalSettings, issue: IssueSettings, folder: Path,
                pdfs: dict[str, Path]) -> list[Path]:
    files = []
    for number, article in enumerate(articles, start=1):
        target = folder / f"{number:02d}_{safe_name(article.first_author_surname, 20)}"
        target.mkdir(parents=True, exist_ok=True)
        meta = target / "metadata.json"
        meta.write_text(json.dumps({"metadata": zenodo_metadata(article, journal, issue)}, indent=2,
                                   ensure_ascii=False), encoding="utf-8")
        (target / "README.txt").write_text(ZENODO_NOTE.format(title=article.title), encoding="utf-8")
        files.append(meta)
        pdf = pdfs.get(article.id)
        if pdf and pdf.is_file():
            shutil.copy2(pdf, target / pdf.name)
    return files


# --------------------------------------------------------------------------- DOAJ

def doaj_xml(articles: list[Article], journal: JournalSettings, issue: IssueSettings, target: Path) -> Path:
    root = ET.Element("records")
    for article in articles:
        record = ET.SubElement(root, "record")
        lang = iso2(language(article))
        ET.SubElement(record, "language").text = lang
        ET.SubElement(record, "publisher").text = journal.publisher
        ET.SubElement(record, "journalTitle").text = journal.title
        if journal.print_issn and journal.print_issn != "0000-0000":
            ET.SubElement(record, "issn").text = journal.print_issn
        if journal.e_issn:
            ET.SubElement(record, "eissn").text = journal.e_issn
        ET.SubElement(record, "publicationDate").text = publication_date(article, issue)
        ET.SubElement(record, "volume").text = str(issue.volume)
        ET.SubElement(record, "issue").text = str(issue.number)
        start, end = pages(article)
        if start:
            ET.SubElement(record, "startPage").text = start
        if end:
            ET.SubElement(record, "endPage").text = end
        if article.doi:
            ET.SubElement(record, "doi").text = article.doi
        ET.SubElement(record, "documentType").text = "article"
        title = ET.SubElement(record, "title", language=lang)
        title.text = article.title + (f": {article.subtitle}" if article.subtitle else "")
        authors = ET.SubElement(record, "authors")
        affiliations: list[str] = []
        for author in article.authors:
            if not author.name.strip():
                continue
            node = ET.SubElement(authors, "author")
            ET.SubElement(node, "name").text = author.name
            if author.email:
                ET.SubElement(node, "email").text = author.email
            if author.affiliation:
                if author.affiliation not in affiliations:
                    affiliations.append(author.affiliation)
                ET.SubElement(node, "affiliationId").text = str(affiliations.index(author.affiliation))
            if author.orcid:
                orcid = author.orcid if author.orcid.startswith("http") else f"https://orcid.org/{author.orcid}"
                ET.SubElement(node, "orcid_id").text = orcid
        if affiliations:
            node = ET.SubElement(record, "affiliationsList")
            for i, name in enumerate(affiliations):
                ET.SubElement(node, "affiliationName", affiliationId=str(i)).text = name
        if article.abstract:
            ET.SubElement(record, "abstract", language=lang).text = article.abstract
        if journal.website:
            ET.SubElement(record, "fullTextUrl", format="pdf").text = journal.website
        if article.keywords:
            node = ET.SubElement(record, "keywords", language=lang)
            for word in article.keywords:
                ET.SubElement(node, "keyword").text = word
    ET.indent(root)
    ET.ElementTree(root).write(target, encoding="utf-8", xml_declaration=True)
    return target


# --------------------------------------------------------------------------- CSV, RIS, BibTeX

CSV_COLUMNS = ["Order", "Title", "Subtitle", "Authors", "Affiliations", "ORCID", "Type", "Language", "Volume",
               "Issue", "Month", "Year", "First page", "Last page", "DOI", "Keywords", "Abstract", "PDF file"]


def article_csv(articles: list[Article], issue: IssueSettings, target: Path, pdfs: dict[str, Path]) -> Path:
    with open(target, "w", newline="", encoding="utf-8-sig") as handle:   # BOM: Excel opens Malayalam correctly
        writer = csv.writer(handle)
        writer.writerow(CSV_COLUMNS)
        for number, a in enumerate(articles, start=1):
            start, end = pages(a)
            writer.writerow([number, a.title, a.subtitle, "; ".join(x.name for x in a.authors if x.name),
                             "; ".join(x.affiliation for x in a.authors if x.affiliation),
                             "; ".join(x.orcid for x in a.authors if x.orcid), a.type,
                             iso2(language(a)), issue.volume, issue.number, issue.month, issue.year, start, end,
                             a.doi, "; ".join(a.keywords), a.abstract,
                             pdfs[a.id].name if a.id in pdfs else ""])
    return target


def ris(articles: list[Article], journal: JournalSettings, issue: IssueSettings, target: Path) -> Path:
    lines = []
    for a in articles:
        start, end = pages(a)
        lines.append("TY  - JOUR")
        lines.append(f"TI  - {a.title}" + (f": {a.subtitle}" if a.subtitle else ""))
        for author in a.authors:
            if author.name.strip():
                given, surname = split_name(author.name)
                lines.append(f"AU  - {surname}, {given}".rstrip(", "))
        lines += [f"JO  - {journal.title}", f"JA  - {journal.abbreviation}", f"VL  - {issue.volume}",
                  f"IS  - {issue.number}", f"PY  - {issue.year}", f"DA  - {publication_date(a, issue)}"]
        if start:
            lines.append(f"SP  - {start}")
        if end:
            lines.append(f"EP  - {end}")
        if journal.print_issn:
            lines.append(f"SN  - {journal.print_issn}")
        if a.doi:
            lines += [f"DO  - {a.doi}", f"UR  - https://doi.org/{a.doi}"]
        if a.abstract:
            lines.append(f"AB  - {a.abstract}")
        lines += [f"KW  - {k}" for k in a.keywords if k]
        lines.append(f"LA  - {iso2(language(a))}")
        lines.append(f"PB  - {journal.publisher}")
        lines.append("ER  - ")
        lines.append("")
    target.write_text("\n".join(lines), encoding="utf-8")
    return target


def bibtex(articles: list[Article], journal: JournalSettings, issue: IssueSettings, target: Path) -> Path:
    entries = []
    used: set[str] = set()
    for a in articles:
        surname = re.sub(r"[^A-Za-z]", "", split_name(a.authors[0].name)[1] if a.authors else "") or "article"
        key = f"{surname.lower()}{issue.year}"
        base, n = key, 1
        while key in used:
            n += 1
            key = f"{base}{chr(ord('a') + n - 1)}"
        used.add(key)
        start, end = pages(a)
        fields = {
            "author": " and ".join(f"{split_name(x.name)[1]}, {split_name(x.name)[0]}".rstrip(", ")
                                   for x in a.authors if x.name.strip()),
            "title": a.title + (f": {a.subtitle}" if a.subtitle else ""),
            "journal": journal.title, "volume": str(issue.volume), "number": str(issue.number),
            "pages": f"{start}--{end}" if start and end and start != end else start,
            "year": str(issue.year), "month": issue.month[:3].lower(), "publisher": journal.publisher,
            "issn": journal.print_issn, "doi": a.doi, "keywords": ", ".join(a.keywords),
            "abstract": a.abstract, "language": language_name(a).lower(),
        }
        body = ",\n".join(f"  {k} = {{{_bib_escape(v)}}}" for k, v in fields.items() if v)
        entries.append(f"@article{{{key},\n{body}\n}}\n")
    target.write_text("\n".join(entries), encoding="utf-8")
    return target


# --------------------------------------------------------------------------- JATS

def jats(article: Article, journal: JournalSettings, issue: IssueSettings, target: Path) -> Path:
    lang = iso2(language(article))
    root = ET.Element("article", {"article-type": "research-article", "dtd-version": "1.3",
                                  "xml:lang": lang, "xmlns:xlink": "http://www.w3.org/1999/xlink"})
    front = ET.SubElement(root, "front")
    jm = ET.SubElement(front, "journal-meta")
    ET.SubElement(jm, "journal-id", {"journal-id-type": "publisher-id"}).text = journal.short_title or journal.title
    group = ET.SubElement(jm, "journal-title-group")
    ET.SubElement(group, "journal-title").text = journal.title
    if journal.abbreviation:
        ET.SubElement(group, "abbrev-journal-title").text = journal.abbreviation
    if journal.print_issn:
        ET.SubElement(jm, "issn", {"pub-type": "ppub"}).text = journal.print_issn
    if journal.e_issn:
        ET.SubElement(jm, "issn", {"pub-type": "epub"}).text = journal.e_issn
    ET.SubElement(ET.SubElement(jm, "publisher"), "publisher-name").text = journal.publisher

    am = ET.SubElement(front, "article-meta")
    if article.doi:
        ET.SubElement(am, "article-id", {"pub-id-type": "doi"}).text = article.doi
    cats = ET.SubElement(ET.SubElement(am, "article-categories"), "subj-group")
    ET.SubElement(cats, "subject").text = article.type
    tg = ET.SubElement(am, "title-group")
    ET.SubElement(tg, "article-title").text = article.title
    if article.subtitle:
        ET.SubElement(tg, "subtitle").text = article.subtitle
    contribs = ET.SubElement(am, "contrib-group")
    affs: list[str] = []
    for author in article.authors:
        if not author.name.strip():
            continue
        contrib = ET.SubElement(contribs, "contrib", {"contrib-type": "author"})
        if author.corresponding:
            contrib.set("corresp", "yes")
        if author.orcid:
            orcid = author.orcid if author.orcid.startswith("http") else f"https://orcid.org/{author.orcid}"
            ET.SubElement(contrib, "contrib-id", {"contrib-id-type": "orcid"}).text = orcid
        given, surname = split_name(author.name)
        name = ET.SubElement(contrib, "name")
        ET.SubElement(name, "surname").text = surname
        if given:
            ET.SubElement(name, "given-names").text = given
        if author.email:
            ET.SubElement(contrib, "email").text = author.email
        if author.affiliation:
            if author.affiliation not in affs:
                affs.append(author.affiliation)
            ET.SubElement(contrib, "xref", {"ref-type": "aff", "rid": f"aff{affs.index(author.affiliation) + 1}"})
    for i, name in enumerate(affs, start=1):
        ET.SubElement(am, "aff", id=f"aff{i}").text = name
    date = publication_date(article, issue).split("-")
    pub = ET.SubElement(am, "pub-date", {"publication-format": "print", "date-type": "pub"})
    ET.SubElement(pub, "day").text = date[2]
    ET.SubElement(pub, "month").text = date[1]
    ET.SubElement(pub, "year").text = date[0]
    ET.SubElement(am, "volume").text = str(issue.volume)
    ET.SubElement(am, "issue").text = str(issue.number)
    start, end = pages(article)
    if start:
        ET.SubElement(am, "fpage").text = start
    if end:
        ET.SubElement(am, "lpage").text = end
    history = {k: v for k, v in (article.dates or {}).items() if v and k in ("received", "accepted")}
    if history:
        hist = ET.SubElement(am, "history")
        for kind, value in history.items():
            ET.SubElement(hist, "date", {"date-type": kind, "iso-8601-date": value}).text = value
    perms = ET.SubElement(am, "permissions")
    ET.SubElement(perms, "copyright-statement").text = copyright_statement(journal)
    ET.SubElement(perms, "copyright-year").text = str(issue.year)
    lic = ET.SubElement(perms, "license")
    ET.SubElement(lic, "license-p").text = journal.licence
    if article.abstract:
        ET.SubElement(ET.SubElement(am, "abstract"), "p").text = article.abstract
    if article.keywords:
        kwd = ET.SubElement(am, "kwd-group", {"xml:lang": lang})
        for word in article.keywords:
            ET.SubElement(kwd, "kwd").text = word

    body = ET.SubElement(root, "body")
    section = None
    for block in article.blocks:
        text = block.text.strip()
        if not text:
            continue
        if block.label in ("heading", "heading1", "heading2", "subheading"):
            section = ET.SubElement(body, "sec")
            ET.SubElement(section, "title").text = text
        elif block.label in ("body", "quote", "list"):
            parent = section if section is not None else body
            ET.SubElement(parent, "disp-quote" if block.label == "quote" else "p").text = text
    refs = references(article)
    if refs:
        ref_list = ET.SubElement(ET.SubElement(root, "back"), "ref-list")
        ET.SubElement(ref_list, "title").text = "References"
        for i, text in enumerate(refs, start=1):
            ref = ET.SubElement(ref_list, "ref", id=f"r{i}")
            ET.SubElement(ref, "mixed-citation").text = text
    ET.indent(root)
    xml = ET.tostring(root, encoding="unicode")
    target.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                      '<!DOCTYPE article PUBLIC "-//NLM//DTD JATS (Z39.96) Journal Publishing DTD v1.3 20210610//EN" '
                      '"JATS-journalpublishing1-3.dtd">\n' + xml + "\n", encoding="utf-8")
    return target


# --------------------------------------------------------------------------- all together

def publishing_files(articles: list[Article], journal: JournalSettings, issue: IssueSettings, folder: Path,
                     pdfs: dict[str, Path] | None = None) -> tuple[list[Path], list[str]]:
    """Write every publishing/indexing file into folder. Returns (files, notes)."""
    pdfs = pdfs or {}
    articles = [a for a in articles if a.import_status == "ok" and a.title.strip()]
    folder.mkdir(parents=True, exist_ok=True)
    stem = issue.slug
    files = [
        article_csv(articles, issue, folder / f"{stem}_articles.csv", pdfs),
        ris(articles, journal, issue, folder / f"{stem}_citations.ris"),
        bibtex(articles, journal, issue, folder / f"{stem}_citations.bib"),
        doaj_xml(articles, journal, issue, folder / f"{stem}_doaj.xml"),
    ]
    jats_dir = folder / "jats"
    jats_dir.mkdir(exist_ok=True)
    for number, article in enumerate(articles, start=1):
        files.append(jats(article, journal, issue,
                          jats_dir / f"{number:02d}_{safe_name(article.first_author_surname, 20)}.xml"))
    files += zenodo_sets(articles, journal, issue, folder / "zenodo", pdfs)
    notes = [f"Publishing and indexing files written to {folder}."]
    missing_pages = [a.title for a in articles if a.start_page is None]
    if missing_pages:
        notes.append("Page numbers are not known yet for some articles; export the issue first so the "
                     "citation files carry page numbers.")
    no_doi = sum(1 for a in articles if not a.doi)
    if no_doi:
        notes.append(f"{no_doi} article(s) have no DOI yet: upload them to Zenodo (see the zenodo folder) "
                     "and type the DOI into each article.")
    return files, notes
