"""Keep the submission register and the issues in step.

Articles reach an issue either through the Submissions screen ("Add to current
issue") or directly on the Issue screen (for example invited articles).
Whichever way, every article in an issue has one submission record, linked by
the issue folder and the article id:

* an article added directly gets a record automatically (status "In issue");
* title, authors, e-mail, type and language corrected on either screen are
  copied to the other;
* the status follows the article: "In issue" while it is in an issue,
  "Published" (with the date) after a final export, and back to "Accepted"
  when it is removed from the issue.
"""

from __future__ import annotations

import re
from datetime import date

from .editorial import IN_ISSUE, Editorial, Register, Submission
from .settings.load_save import IssueFolder, JournalFolder
from .settings.models import Article, Author


def full_title(article: Article) -> str:
    title = " ".join((article.title or "").split())
    subtitle = " ".join((article.subtitle or "").split())
    return f"{title}: {subtitle}" if title and subtitle else title


def split_names(text: str) -> list[str]:
    return [n.strip() for n in re.split(r"\s*(?:,|;|\band\b|&)\s*", text or "") if n.strip()]


def _language(article: Article) -> str:
    try:
        from .outputs.metadata import language

        return "Malayalam" if language(article) == "mal" else "English"
    except Exception:
        return "English"


def _email(article: Article) -> str:
    chosen = next((a for a in article.authors if a.corresponding and a.email), None) or \
        next((a for a in article.authors if a.email), None)
    return chosen.email if chosen else ""


def article_to_submission(article: Article, sub: Submission) -> bool:
    """Copy the article's details into its submission record. Returns True if anything changed."""
    before = (sub.title, sub.authors, sub.corresponding_email, sub.article_type, sub.language)
    sub.title = full_title(article) or sub.title
    names = [a.name.strip() for a in article.authors if a.name.strip()]
    if names:
        sub.authors = ", ".join(names)
    sub.corresponding_email = _email(article) or sub.corresponding_email
    sub.article_type = article.type or sub.article_type
    sub.language = _language(article)
    return before != (sub.title, sub.authors, sub.corresponding_email, sub.article_type, sub.language)


def submission_to_article(sub: Submission, article: Article) -> bool:
    """Copy the submission's corrected details into the article. Returns True if anything changed."""
    before = article.to_dict()
    title = " ".join((sub.title or "").split())
    if title and title != full_title(article):
        if article.subtitle and ": " in title:
            article.title, article.subtitle = (part.strip() for part in title.split(": ", 1))
        elif article.subtitle and title.endswith(article.subtitle):
            article.title = title[: -len(article.subtitle)].rstrip(" :")
        else:
            article.title, article.subtitle = title, ""
    names = split_names(sub.authors)
    if names:
        for i, name in enumerate(names):
            if i < len(article.authors):
                article.authors[i].name = name          # ORCID, affiliation and e-mail stay
            else:
                article.authors.append(Author(name=name))
        del article.authors[len(names):]
    if sub.corresponding_email and sub.corresponding_email != _email(article) and article.authors:
        target = next((a for a in article.authors if a.corresponding), article.authors[0])
        target.email = sub.corresponding_email
    if sub.article_type:
        article.type = sub.article_type
    if sub.received and not article.dates.get("received"):
        article.dates["received"] = sub.received
    if sub.decision == "Accepted" and sub.decision_date and not article.dates.get("accepted"):
        article.dates["accepted"] = sub.decision_date
    return article.to_dict() != before


def _linked(sub: Submission, issue_folder: IssueFolder, label: str) -> bool:
    if not sub.article_id:
        return False
    if sub.issue_folder:
        return sub.issue_folder == issue_folder.path.name
    return sub.issue_label == label


def find(register: Register, issue_folder: IssueFolder, label: str, article_id: str) -> Submission | None:
    return next((s for s in register.submissions
                 if s.article_id == article_id and _linked(s, issue_folder, label)), None)


def link(sub: Submission, issue_folder: IssueFolder, label: str, article_id: str) -> None:
    sub.article_id = article_id
    sub.issue_label = label
    sub.issue_folder = issue_folder.path.name
    if sub.status != "Published":
        sub.status = IN_ISSUE


def sync_issue(journal_folder: JournalFolder, issue_folder: IssueFolder) -> int:
    """Give every article in the issue a submission record and update the links and statuses.

    Returns the number of records added or changed (0 = nothing written).
    """
    editorial = Editorial(journal_folder)
    register = editorial.load()
    settings = issue_folder.load()
    label = settings.label
    articles = issue_folder.load_articles(settings)
    ids = {a.id for a in articles}
    changed = 0
    for article in articles:
        sub = find(register, issue_folder, label, article.id)
        if sub is None:
            received = article.dates.get("received") or date.today().isoformat()
            sub = Submission(number=editorial.next_number(register), received=received,
                             notes="Added directly on the Issue screen.")
            if article.dates.get("accepted"):
                sub.decision, sub.decision_date = "Accepted", article.dates["accepted"]
            register.submissions.append(sub)
            article_to_submission(article, sub)
            link(sub, issue_folder, label, article.id)
            original = issue_folder.path / article.source_file if article.source_file else None
            if original is not None and original.is_file():
                try:
                    editorial.add_version(sub, original)     # the manuscript as received, kept with the record
                except OSError:
                    pass
            changed += 1
            continue
        if sub.issue_label != label or sub.issue_folder != issue_folder.path.name or \
                sub.status not in (IN_ISSUE, "Published"):
            link(sub, issue_folder, label, article.id)
            changed += 1
        if not sub.title and article_to_submission(article, sub):
            changed += 1
    for sub in register.submissions:
        if _linked(sub, issue_folder, label) and sub.article_id not in ids:
            removed_from_issue(sub)
            changed += 1
    if changed:
        editorial.save(register)
    return changed


def removed_from_issue(sub: Submission) -> None:
    sub.article_id = ""
    sub.issue_label = ""
    sub.issue_folder = ""
    sub.published = ""
    sub.status = "Accepted"


def article_saved(journal_folder: JournalFolder, issue_folder: IssueFolder, article: Article) -> None:
    """The article's details were edited on the Issue screen: update its submission record."""
    editorial = Editorial(journal_folder)
    register = editorial.load()
    sub = find(register, issue_folder, issue_folder.load().label, article.id)
    if sub is None:
        sync_issue(journal_folder, issue_folder)
        return
    if article_to_submission(article, sub):
        editorial.save(register)


def submission_saved(journal_folder: JournalFolder, sub: Submission) -> bool:
    """The submission's details were corrected: update the linked article. Returns True if it changed."""
    if not sub.article_id:
        return False
    for issue_folder in journal_folder.list_issues():
        settings = issue_folder.load()
        if _linked(sub, issue_folder, settings.label) and sub.article_id in settings.article_order:
            article = issue_folder.load_article(sub.article_id)
            if submission_to_article(sub, article):
                from .article_sync import details_to_blocks

                details_to_blocks(article)          # the working copy of the Word file follows
                issue_folder.save_article(article)
                settings.pages_up_to_date = False
                issue_folder.save(settings)
                return True
            return False
    return False


def mark_published(journal_folder: JournalFolder, issue_folder: IssueFolder, when: str | None = None) -> int:
    """After a final (not proof) export: the issue's submissions become Published with the date."""
    sync_issue(journal_folder, issue_folder)
    editorial = Editorial(journal_folder)
    register = editorial.load()
    settings = issue_folder.load()
    when = when or date.today().isoformat()
    count = 0
    for sub in register.submissions:
        if _linked(sub, issue_folder, settings.label) and sub.article_id in settings.article_order:
            if sub.status != "Published" or not sub.published:
                sub.status = "Published"
                sub.published = sub.published or when
                count += 1
    if count:
        editorial.save(register)
    return count
