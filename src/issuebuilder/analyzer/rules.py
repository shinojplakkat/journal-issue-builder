"""Labelling rules for the parts of a Word article (blueprint M4).

All rules are in this one file so they can be improved from real samples.
Each paragraph gets a label and a confidence between 0 and 1. Anything
below LOW_CONFIDENCE is highlighted on the review screen.
"""

from __future__ import annotations

import re

from ..importers.docx_reader import Paragraph
from .orcid import ORCID_PATTERN

LABELS = [
    "title", "subtitle", "author", "orcid", "email", "institution",
    "abstract", "keywords", "heading1", "heading2", "body", "references",
    "other", "ignore",
]
LOW_CONFIDENCE = 0.6

# Parts of the article before the abstract / first heading.
FRONT_LABELS = {"title", "subtitle", "author", "orcid", "email", "institution"}

MALAYALAM_TEXT = re.compile(r"[\u0D00-\u0D7F]")
DEVANAGARI_TEXT = re.compile(r"[\u0900-\u097F]")
NO_CAPITALS_TEXT = re.compile(r"[\u0D00-\u0D7F\u0900-\u097F]")      # scripts without capital letters
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
INSTITUTION_WORDS = re.compile(
    r"\b(university|universiti|department|dept\.?|institute|college|school|faculty|centre|center|"
    r"academy|kalamandalam|research|laboratory|hospital|vidyalaya|vidyapeeth|mahavidyalaya)\b"
    # Malayalam: university, college, department, school, institute, research, professor, Kalamandalam
    r"|സർവ(്വ)?കലാശാല|സര്‍വ(്വ)?കലാശാല|കോളേജ്|കോളജ്|വകുപ്പ്|വിഭാഗം|സ്കൂൾ|വിദ്യാലയ|സ്ഥാപനം|ഗവേഷണ|ഗവേഷക|"
    r"പ്രൊഫസർ|പ്രൊഫസര്‍|അദ്ധ്യാപക|അധ്യാപക|കലാമണ്ഡലം|കേന്ദ്രം"
    # Sanskrit / Hindi in Devanagari: department, university, college, institute, Kalamandalam
    r"|विभाग|विश्वविद्यालय|महाविद्यालय|विद्यापीठ|संस्थान|शोधकेन्द्र|अनुसन्धान|कलामण्डल|आचार्य|प्राध्यापक",
    re.IGNORECASE,
)
# Postal addresses ("Address: Vallathol Nagar, Cheruthuruthy, Thrissur", "Kerala 679531").
ADDRESS_START = re.compile(r"^\s*(postal\s+)?(address|addr\.?|വിലാസം)\s*[:\-–]", re.IGNORECASE)
ADDRESS_WORDS = re.compile(
    r"\b(nagar|p\.\s*o\.?|post\s+office|dist\.?|district|taluk|road|street|lane|kerala|tamil\s+nadu|"
    r"karnataka|india|pin(\s*code)?)\b|\b\d{6}\b|\b\d{3}\s\d{3}\b",
    re.IGNORECASE,
)
# Malayalam: "summary/abstract" and "key words" as authors write them.
ML_ABSTRACT = r"സംഗ്രഹം|പ്രബന്ധസംഗ്രഹം|പ്രബന്ധ സംഗ്രഹം|സംക്ഷിപ്തം|സംക്ഷേപം|സാരാംശം|സാരസംഗ്രഹം"
ML_KEYWORDS = (r"താക്കോൽ\s*വാക്കുകൾ|താക്കോല്‍\s*വാക്കുകള്‍|താക്കോൽ\s*പദങ്ങൾ|താക്കോല്‍\s*പദങ്ങള്‍|"
               r"സൂചക\s*പദങ്ങൾ|സൂചക\s*പദങ്ങള്‍|സൂചകപദങ്ങൾ|മുഖ്യ\s*പദങ്ങൾ|പ്രധാന\s*പദങ്ങൾ|"
               r"പ്രധാന\s*വാക്കുകൾ|ബീജ\s*പദങ്ങൾ|ബീജപദങ്ങൾ|താക്കോൽവാക്കുകൾ")
ML_REFERENCES = (r"ഗ്രന്ഥസൂചി|ഗ്രന്ഥസൂചിക|സഹായക\s*ഗ്രന്ഥങ്ങൾ|സഹായക\s*ഗ്രന്ഥങ്ങള്‍|സഹായകഗ്രന്ഥങ്ങൾ|"
                 r"സഹായ\s*ഗ്രന്ഥങ്ങൾ|അവലംബം|അവലംബങ്ങൾ|അവലംബഗ്രന്ഥങ്ങൾ|റഫറൻസുകൾ|റഫറന്‍സുകള്‍|ഗ്രന്ഥ\s*സൂചി")
# Sanskrit (Devanagari): abstract, keywords and references headings.
SA_ABSTRACT = r"सारांशः|सारांश|सारसङ्क्षेपः|सारसंक्षेपः|संक्षेपः|सारः|शोधसारः|शोधसार|प्रबन्धसारः"
SA_KEYWORDS = r"मुख्यशब्दाः|मुख्य\s*शब्दाः|मुख्यशब्द|कुञ्जीशब्दाः|कुंजीशब्दाः|बीजशब्दाः|कूटशब्दाः|मूलशब्दाः"
SA_REFERENCES = r"ग्रन्थसूची|ग्रंथसूची|सन्दर्भग्रन्थसूची|सन्दर्भग्रन्थाः|संदर्भग्रंथसूची|सहायकग्रन्थाः|सन्दर्भाः"
ML_ABSTRACT += "|" + SA_ABSTRACT
ML_KEYWORDS += "|" + SA_KEYWORDS
ML_REFERENCES += "|" + SA_REFERENCES
WORD_END = r"(?![\w\u0D00-\u0D7F\u0900-\u097F])"
ABSTRACT_START = re.compile(r"^\s*(abstract|summary|" + ML_ABSTRACT + ")" + WORD_END + r"\s*[:.\-–—]?\s*",
                            re.IGNORECASE)
KEYWORDS_START = re.compile(r"^\s*(key\s*-?\s*words?|index terms|" + ML_KEYWORDS + ")" + WORD_END
                            + r"\s*[:.\-–—]?\s*", re.IGNORECASE)
REFERENCES_HEADING = re.compile(
    r"^\s*(\d+\.?\s*)?(references|bibliography|works cited|works consulted|literature cited|sources|"
    + ML_REFERENCES + r")\s*:?\s*$",
    re.IGNORECASE,
)
OTHER_HEADING = re.compile(
    r"^\s*(\d+\.?\s*)?(acknowledge?ments?|funding|conflicts? of interest|declarations?|"
    r"competing interests?|author contributions?|data availability|notes on contributors?)\b",
    re.IGNORECASE,
)
NUMBERED_SUBHEADING = re.compile(r"^\s*\d+\.\d+(\.\d+)*\.?\s+\S")
NUMBERED_HEADING = re.compile(r"^\s*(\d+|[IVX]+)\.?\s+[A-Z]")


def is_heading_style(style: str) -> int:
    """1 or 2 for Word heading styles ('Heading 1', 'Heading 2', ...), else 0."""
    match = re.match(r"heading\s*(\d)", style.strip(), re.IGNORECASE)
    if match:
        return 1 if match.group(1) == "1" else 2
    return 0


def looks_like_heading(p: Paragraph, body_size: float) -> float:
    """Confidence that a paragraph is a heading even without a heading style."""
    if p.words > 14 or p.text.rstrip().endswith((".", ",", ";")) and not NUMBERED_HEADING.match(p.text):
        return 0.0
    score = 0.0
    if p.bold:
        score += 0.5
    if p.size and body_size and p.size > body_size + 0.5:
        score += 0.2
    if NUMBERED_HEADING.match(p.text) or NUMBERED_SUBHEADING.match(p.text):
        score += 0.2
    if p.text.isupper() and p.words <= 10:
        score += 0.2
    return min(score, 0.85)


def looks_like_name(text: str) -> bool:
    """A short line of capitalised words: 'A. Smith', 'Priya Nair¹, Rahul K.*'."""
    if EMAIL.search(text) or INSTITUTION_WORDS.search(text) or ADDRESS_START.search(text):
        return False
    if ADDRESS_WORDS.search(text) and len(re.findall(r",", text)) >= 1:
        return False
    cleaned = re.sub(r"[\d*†‡§,;&()]|\band\b", " ", text)
    words = [w for w in cleaned.split() if w]
    if not words or len(words) > 16:
        return False
    # A name line does not end like a sentence ("A. K. Rao" ends in a letter).
    if text.rstrip().endswith((".", ":")) and len(words) > 4:
        return False
    if NO_CAPITALS_TEXT.search(text):
        # Malayalam and Devanagari have no capitals: a short line (at most 6 words per name, a
        # few names) with no sentence ending, institution or e-mail is a name line.
        names = [n for n in re.split(r"[,;&]|\band\b|\s+ഉം\s+|\s+എന്നിവർ", text) if n.strip()]
        return len(words) <= 12 and all(len(n.split()) <= 6 for n in names) \
            and not text.rstrip().endswith(("।", "॥", ".", "?", ":"))
    capitalised = sum(1 for w in words if w[0].isupper() or not w[0].isalpha())
    return capitalised / len(words) >= 0.75


def label_paragraphs(paragraphs: list[Paragraph], body_size: float) -> list[tuple[str, float]]:
    """Return (label, confidence) for each paragraph, in order."""
    n = len(paragraphs)
    result: list[tuple[str, float]] = [("body", 0.7)] * n
    if not n:
        return result

    # 1. Title: the Word "Title" style, else the largest or bold text near the top.
    title_index = None
    for k, p in enumerate(paragraphs[:8]):
        if p.style.lower() in ("title", "titel", "titre"):
            title_index, title_conf = k, 0.97
            break
    if title_index is None:
        top = paragraphs[:5]
        biggest = max(top, key=lambda p: p.size)
        if biggest.size > body_size + 1:
            title_index, title_conf = paragraphs.index(biggest), 0.85
        elif top[0].bold or top[0].centred:
            title_index, title_conf = 0, 0.75
        else:
            title_index, title_conf = 0, 0.5
    # Anything before the title (journal name, "Research article" ...) is ignored.
    for k in range(title_index):
        result[k] = ("ignore", 0.5)
    result[title_index] = ("title", title_conf)

    # 2. Find the abstract, keywords and references markers.
    abstract_at = next((k for k, p in enumerate(paragraphs) if k > title_index and ABSTRACT_START.match(p.text)), None)
    keywords_at = next((k for k, p in enumerate(paragraphs) if k > title_index and KEYWORDS_START.match(p.text)), None)
    references_at = next((k for k, p in enumerate(paragraphs) if k > title_index and REFERENCES_HEADING.match(p.text)), None)

    # The front block runs from after the title to the abstract (or first heading).
    first_heading = next(
        (k for k, p in enumerate(paragraphs) if k > title_index
         and (is_heading_style(p.style) or looks_like_heading(p, body_size) >= 0.6)
         and not looks_like_name(p.text)),
        None,
    )
    front_end = min(x for x in (abstract_at, keywords_at, first_heading, n) if x is not None)
    # Without an abstract, do not let a long front block swallow body text.
    front_end = min(front_end, title_index + 12)

    for k in range(title_index + 1, front_end):
        p = paragraphs[k]
        text = p.text
        if k == title_index + 1 and (p.italic or (p.size and p.size < paragraphs[title_index].size and p.size > body_size)) \
                and not looks_like_name(text) and not INSTITUTION_WORDS.search(text):
            result[k] = ("subtitle", 0.65)
        elif ORCID_PATTERN.search(text) and len(text) < 80:
            result[k] = ("orcid", 0.95)
        elif EMAIL.search(text) and p.words <= 8:
            result[k] = ("email", 0.9)
        elif ADDRESS_START.search(text) and p.words <= 40:
            result[k] = ("institution", 0.7)
        elif INSTITUTION_WORDS.search(text) and p.words <= 30:
            result[k] = ("institution", 0.8)
        elif looks_like_name(text):
            result[k] = ("author", 0.75 if p.words <= 12 else 0.55)
        elif p.words > 40:
            # A long paragraph here is probably the start of the text.
            result[k] = ("body", 0.5)
        else:
            result[k] = ("author", 0.45)

    # 3. Abstract: the "Abstract" paragraph itself, and following paragraphs
    # until keywords or a heading.
    if abstract_at is not None:
        result[abstract_at] = ("abstract", 0.95)
        bare_heading = paragraphs[abstract_at].words <= 2   # just "Abstract"
        # Following paragraphs belong to the abstract up to the keywords or a
        # heading. If the text came on the same line ("Abstract: ...") and there
        # is no keywords line to stop at, take only that one paragraph.
        if bare_heading or keywords_at is not None:
            k = abstract_at + 1
            limit = keywords_at if keywords_at is not None else abstract_at + 6
            while k < min(n, limit):
                p = paragraphs[k]
                if is_heading_style(p.style) or looks_like_heading(p, body_size) >= 0.6:
                    break
                result[k] = ("abstract", 0.75)
                k += 1
    if keywords_at is not None:
        result[keywords_at] = ("keywords", 0.95)

    # 4. Body: headings, other sections, references.
    start = max(x for x in (front_end, (abstract_at or 0) + 1, (keywords_at or 0) + 1) if x is not None)
    in_other = False
    for k in range(start, n):
        if result[k][0] in ("abstract", "keywords"):
            continue
        p = paragraphs[k]
        if references_at is not None and k > references_at:
            result[k] = ("references", 0.9)
            continue
        if k == references_at:
            result[k] = ("heading1", 0.95)
            continue
        level = is_heading_style(p.style)
        if OTHER_HEADING.match(p.text) and (level or looks_like_heading(p, body_size) >= 0.5 or p.words <= 6):
            result[k] = ("other", 0.8)
            in_other = True
            continue
        if level:
            result[k] = (f"heading{level}", 0.95)
            in_other = False
            continue
        score = looks_like_heading(p, body_size)
        if score >= 0.5:
            level = 2 if NUMBERED_SUBHEADING.match(p.text) or (p.italic and not p.bold) else 1
            result[k] = (f"heading{level}", score)
            in_other = False
            continue
        result[k] = ("other", 0.7) if in_other else ("body", 0.8 if p.words > 12 else 0.65)
    return result
