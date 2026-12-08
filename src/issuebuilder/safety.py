"""Backups, the activity log and article version history.

Backups: a zip of the whole journal folder (details, issues, articles,
editorial register) without the rebuildable work files and outputs. Made
automatically when the program closes and before every export, into the
backup folder and, when it is plugged in, the pen-drive folder. The newest
50 copies are kept in each place.

Activity log: one line per action (who, when, what), shown to the admin only.

History: every save of an article keeps the previous version, so changes to
details and labels can be undone.
"""

from __future__ import annotations

import json
import os
import shutil
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .settings.load_save import JournalFolder, read_json, write_json

KEEP = 50
# Rebuildable files are left out; the exported PDFs (output/) are kept, except
# the large print-shop files in output/print, so published issues are archived.
# The work folder keeps each article's working copy (clean.docx, the text
# taken from a PDF, the OCR copy), which the editor may have corrected, so it
# is kept; only its rebuildable layout files are left out.
SKIP_DIRS = {"removed", "__pycache__", "backups", "_preview", "print", "history_tmp",
             "_layout", "_cover", "_matter", "_spine", "_preview", "pdf"}
SKIP_FILES = {"article.pdf", "article.key"}
NOT_FINGERPRINTED = {"activity_log.jsonl"}
HISTORY_KEEP = 30


# --------------------------------------------------------------------------- settings

def settings_file() -> Path:
    from .auth import accounts_file

    return accounts_file().with_name("backup.json")


@dataclass
class BackupSettings:
    folder: str = ""          # empty = <journal>/backups
    pen_drive: str = ""       # folder on the pen drive; skipped when not plugged in
    on_close: bool = True
    before_export: bool = True
    keep: int = KEEP
    last_backup: str = ""
    fingerprints: dict[str, str] = field(default_factory=dict)   # journal folder -> state at last backup
    pending_pen_drive: list[str] = field(default_factory=list)   # copies waiting for the pen drive

    @classmethod
    def load(cls) -> "BackupSettings":
        path = settings_file()
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
            return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
        return cls()

    def save(self) -> None:
        path = settings_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.__dict__, indent=2), encoding="utf-8")


def backup_folder(journal: JournalFolder, settings: BackupSettings) -> Path:
    return Path(settings.folder) if settings.folder else journal.root / "backups"


# --------------------------------------------------------------------------- backups

def _included(journal: JournalFolder, folder: Path):
    """Files that go into a backup, as (path, name in the zip)."""
    root = journal.root
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS
                             and (here / d).resolve() != folder.resolve())
        for name in sorted(filenames):
            path = here / name
            if path.suffix == ".tmp" or name.startswith("journal-backup_") or name in SKIP_FILES:
                continue
            yield path, path.relative_to(root).as_posix()


def fingerprint(journal: JournalFolder, settings: BackupSettings) -> str:
    """Names, sizes and times of the files a backup would hold."""
    import hashlib

    digest = hashlib.sha1()
    for path, name in _included(journal, backup_folder(journal, settings)):
        if name in NOT_FINGERPRINTED:
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        digest.update(f"{name}|{stat.st_size}|{stat.st_mtime_ns}\n".encode("utf-8", "replace"))
    return digest.hexdigest()


def backups_size(journal: JournalFolder, settings: BackupSettings | None = None) -> int:
    return sum(p.stat().st_size for p in list_backups(journal, settings))


def make_backup(journal: JournalFolder, reason: str = "manual", settings: BackupSettings | None = None,
                user: str = "") -> tuple[Path | None, list[str]]:
    """Zip the journal; copy to the pen drive if present. Returns (zip, notes).

    Automatic backups (any reason but "manual") are skipped when nothing has
    changed since the last backup; then the zip is None.
    """
    settings = settings or BackupSettings.load()
    notes: list[str] = []
    folder = backup_folder(journal, settings)
    state = fingerprint(journal, settings)
    key = str(journal.root.resolve())
    if reason != "manual" and settings.fingerprints.get(key) == state and list_backups(journal, settings):
        return None, ["Nothing has changed since the last backup, so no new copy was made."]
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    target = folder / f"journal-backup_{stamp}_{reason}.zip"
    count = 2
    while target.exists():
        target = folder / f"journal-backup_{stamp}-{count}_{reason}.zip"
        count += 1
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, name in _included(journal, folder):
            if path.resolve() != target.resolve():
                archive.write(path, name)
    settings.fingerprints[key] = state
    settings.last_backup = datetime.now().isoformat(timespec="seconds")

    if settings.pen_drive:
        pending = [p for p in settings.pending_pen_drive if Path(p).is_file()] + [str(target)]
        pen = Path(settings.pen_drive)
        if _plugged_in(pen):
            pen.mkdir(parents=True, exist_ok=True)
            for item in dict.fromkeys(pending):
                if Path(item).is_file():
                    shutil.copy(item, pen / Path(item).name)
            _prune(pen, settings.keep)
            settings.pending_pen_drive = []
            notes.append(f"Backup copied to the pen drive ({pen}).")
        else:
            settings.pending_pen_drive = list(dict.fromkeys(pending))[-settings.keep:]
            notes.append("The pen drive is not plugged in: the backup was saved in the backup folder and will be "
                         "copied to the pen drive next time it is present.")
    _prune(folder, settings.keep)
    settings.pending_pen_drive = [p for p in settings.pending_pen_drive if Path(p).is_file()]
    settings.save()
    log(journal, user, "Backup", f"{reason}: {target.name}")
    return target, notes


def _plugged_in(pen_folder: Path) -> bool:
    """The pen drive is present when its backup folder can be seen.

    The folder chosen on the drive must exist. On Windows a missing folder is
    created when its drive letter is present and is a removable drive. (On
    Linux the mount point's parent, /media/<user>, is there even when the
    drive is not, so the folder itself must exist.)
    """
    if pen_folder.is_dir():
        return True
    if os.name == "nt" and pen_folder.anchor and Path(pen_folder.anchor).exists():
        try:
            import ctypes

            DRIVE_REMOVABLE = 2
            return ctypes.windll.kernel32.GetDriveTypeW(pen_folder.anchor) == DRIVE_REMOVABLE
        except (AttributeError, OSError):
            return False
    return False


def _prune(folder: Path, keep: int) -> None:
    copies = _by_age(folder)
    for old in copies[:-keep] if keep > 0 else []:
        old.unlink(missing_ok=True)


def list_backups(journal: JournalFolder, settings: BackupSettings | None = None) -> list[Path]:
    settings = settings or BackupSettings.load()
    folder = backup_folder(journal, settings)
    return list(reversed(_by_age(folder))) if folder.is_dir() else []


def _by_age(folder: Path) -> list[Path]:
    """Oldest first, by modification time (names can tie within a second)."""
    return sorted(folder.glob("journal-backup_*.zip"), key=lambda p: (p.stat().st_mtime_ns, p.name))


def restore_backup(archive: Path, target_root: Path) -> Path:
    """Unpack a backup into an EMPTY folder (the current journal is never overwritten)."""
    target_root = Path(target_root)
    if target_root.exists() and any(target_root.iterdir()):
        raise FileExistsError("Choose an empty folder to restore into; the current journal is not overwritten.")
    target_root.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        base = target_root.resolve()
        for member in zf.namelist():
            destination = (target_root / member).resolve()
            if destination != base and not destination.is_relative_to(base):
                raise ValueError("The backup contains an unsafe path and was not restored.")
        zf.extractall(target_root)
    if not (target_root / "journal.json").is_file():
        raise ValueError("This zip file is not a journal backup.")
    return target_root


# --------------------------------------------------------------------------- program versions

def _version_tuple(text: str) -> tuple[int, ...]:
    parts = []
    for piece in (text or "0").split("."):
        digits = "".join(c for c in piece if c.isdigit())
        parts.append(int(digits or 0))
    return tuple(parts)


def check_program_version(journal: JournalFolder, user: str = "") -> tuple[str, list[str]]:
    """Compare the journal with this program.

    Returns ("newer", notes) when a newer version saved the journal (opening it
    here and saving can lose that version's settings), ("upgraded", notes) the
    first time this version opens a journal from an older one (a backup is made
    first and the journal is marked), or ("same", []).
    """
    from . import __version__

    settings = journal.load_journal()
    saved = settings.saved_with_version
    if saved and _version_tuple(saved) > _version_tuple(__version__):
        return "newer", [f"This journal was last saved by version {saved}, newer than this program "
                         f"({__version__}). Settings added in the newer version can be lost if you save here. "
                         "Install the newer version, or open the journal only to look."]
    if saved == __version__:
        return "same", []
    notes: list[str] = []
    try:
        target, backup_notes = make_backup(journal, "before-upgrade", user=user)
        if target is not None:
            notes.append(f"Before this version first used the journal, a backup was made: {target.name}.")
        notes += [n for n in backup_notes if "pen drive" in n]
    except Exception as problem:   # never block opening the journal
        notes.append(f"The backup before the upgrade could not be made: {problem}")
    journal.save_journal(settings)
    log(journal, user, "Opened with a new program version", f"{saved or 'older'} → {__version__}")
    return "upgraded", notes


# --------------------------------------------------------------------------- activity log

def log_file(journal: JournalFolder) -> Path:
    return journal.root / "activity_log.jsonl"


def log(journal: JournalFolder | None, user: str, action: str, detail: str = "") -> None:
    """Append one line to the activity log. Never stops the work if it fails."""
    if journal is None:
        return
    try:
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "user": user or "-",
                 "action": action, "detail": detail}
        with open(log_file(journal), "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass


def read_log(journal: JournalFolder, limit: int = 2000) -> list[dict]:
    path = log_file(journal)
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()[-limit:]
    entries = []
    for line in reversed(lines):
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    return entries


# --------------------------------------------------------------------------- article history

def history_dir(article_file: Path) -> Path:
    return article_file.parent / "history"


def keep_history(article_file: Path) -> None:
    """Before an article file is overwritten, keep the current version."""
    if not article_file.is_file():
        return
    folder = history_dir(article_file)
    folder.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S_%f")
    (folder / f"{stamp}.json").write_bytes(article_file.read_bytes())
    for old in sorted(folder.glob("*.json"))[:-HISTORY_KEEP]:
        old.unlink(missing_ok=True)


def article_versions(article_file: Path) -> list[Path]:
    folder = history_dir(article_file)
    return sorted(folder.glob("*.json"), reverse=True) if folder.is_dir() else []


def restore_version(article_file: Path, version: Path) -> None:
    keep_history(article_file)
    write_json(article_file, read_json(version))
