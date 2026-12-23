"""LibreOffice wrapper. The user installs LibreOffice; we only find and call it."""

from __future__ import annotations

import atexit
import shutil
import tempfile
import threading
from pathlib import Path

from .external import ExternalTool, windows_program_files

LIBREOFFICE = ExternalTool(
    name="LibreOffice",
    commands=["soffice", "libreoffice"],
    version_args=["--version"],
    install_hint=(
        "Please install LibreOffice from https://www.libreoffice.org/download/ "
        "(on Ubuntu: sudo apt install libreoffice), then start this program again."
    ),
    extra_places=[
        *windows_program_files("LibreOffice", "program", "soffice.exe"),
        Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
    ],
)


class ConversionError(RuntimeError):
    pass


_SHARED_LOCK = threading.Lock()
_SHARED_PROFILE: Path | None = None


def _shared_profile() -> Path:
    """One private LibreOffice profile for this session. Making a profile is the slow part of
    starting LibreOffice (several seconds on Windows), so later conversions reuse it."""
    global _SHARED_PROFILE
    if _SHARED_PROFILE is None or not _SHARED_PROFILE.parent.exists():
        _SHARED_PROFILE = Path(tempfile.mkdtemp(prefix="issuebuilder-lo-session-")) / "profile"
        atexit.register(shutil.rmtree, _SHARED_PROFILE.parent, True)
    return _SHARED_PROFILE


def _forget_shared_profile() -> None:
    global _SHARED_PROFILE
    if _SHARED_PROFILE is not None:
        shutil.rmtree(_SHARED_PROFILE, ignore_errors=True)


def _run(files: list[Path], filter_name: str, outdir: Path, timeout: float, profile: Path):
    return LIBREOFFICE.run(
        [
            f"-env:UserInstallation={profile.as_uri()}",
            "--headless", "--norestore", "--nolockcheck",
            "--convert-to", filter_name,
            "--outdir", str(outdir),
            *[str(f) for f in files],
        ],
        timeout=timeout,
    )


def _produced(files: list[Path], target: str, outdir: Path) -> dict[Path, Path]:
    done = {}
    for source in files:
        produced = outdir / (Path(source).stem + "." + target)
        if produced.is_file() and produced.stat().st_size > 0:
            done[Path(source)] = produced
    return done


def convert(files: list[Path], target: str, outdir: Path, timeout: float = 600) -> dict[Path, Path]:
    """Convert files with LibreOffice; target is "pdf" or "docx".

    Returns {source: converted file}. Files that failed are left out, so one
    bad file never stops the rest (blueprint M3).

    A private LibreOffice profile is used, so the conversion works even when
    the editor has LibreOffice open on the screen at the same time. The profile
    is kept for the session and reused; a conversion that starts while another
    is running (or after a failed one) uses a fresh profile of its own.
    """
    outdir.mkdir(parents=True, exist_ok=True)
    if not files:
        return {}
    filter_name = {"pdf": "pdf", "docx": "docx:MS Word 2007 XML"}[target]
    result = None
    if _SHARED_LOCK.acquire(blocking=False):
        try:
            try:
                _run(files, filter_name, outdir, timeout, _shared_profile())
            except Exception:
                _forget_shared_profile()          # a stuck or broken profile is made again next time
                raise
            done = _produced(files, target, outdir)
            if done:
                return done
            _forget_shared_profile()              # nothing came out: try once more with a fresh profile
        finally:
            _SHARED_LOCK.release()
    profile = Path(tempfile.mkdtemp(prefix="issuebuilder-lo-"))
    try:
        result = _run(files, filter_name, outdir, timeout, profile)
    finally:
        shutil.rmtree(profile, ignore_errors=True)

    done = _produced(files, target, outdir)
    if not done and files:
        detail = (result.stderr or result.stdout or "").strip()[-400:]
        raise ConversionError(f"LibreOffice could not convert the file(s). {detail}")
    return done


def convert_one(source: Path, target: str, outdir: Path) -> Path:
    done = convert([source], target, outdir)
    if Path(source) not in done:
        raise ConversionError(f"LibreOffice could not convert {Path(source).name}.")
    return done[Path(source)]
