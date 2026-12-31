"""Ghostscript wrapper. Optional: used for grayscale print files and PDF/A output."""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pikepdf

from .external import ExternalTool

GHOSTSCRIPT = ExternalTool(
    name="Ghostscript",
    # gswin64c / gswin32c are the console versions installed on Windows.
    commands=["gs", "gswin64c", "gswin32c"],
    version_args=["--version"],
    install_hint=(
        "Optional. Without it, grayscale conversion and PDF/A output are unavailable. "
        "Install from https://www.ghostscript.com/releases/ (on Ubuntu: sudo apt install ghostscript)."
    ),
    required=False,
)


def _search_paths() -> list[Path]:
    """Read Ghostscript's own library search paths for its PDF/A definition file."""
    result = GHOSTSCRIPT.run(["-h"], timeout=60)
    text = result.stdout + "\n" + result.stderr
    match = re.search(r"Search path:\s*(.*?)(?:\n\s*(?:For more information|Ghostscript is also)|\Z)",
                      text, re.S | re.I)
    if not match:
        return []
    paths = []
    for item in re.split(r"\s+:\s*", match.group(1)):
        item = item.strip().strip(";:")
        if item:
            paths.append(Path(item))
    return paths


_BUILT_IN_DEFINITION = """%!
% PDF/A prefix (the same steps as Ghostscript's lib/PDFA_def.ps), used when the
% installed Ghostscript does not ship that file.
/ICCProfile (srgb.icc) def
[/_objdef {icc_PDFA} /type /stream /OBJ pdfmark
[{icc_PDFA} << /N 3 >> /PUT pdfmark
[{icc_PDFA} ICCProfile (r) file /PUT pdfmark
[/_objdef {OutputIntent_PDFA} /type /dict /OBJ pdfmark
[{OutputIntent_PDFA} <<
  /Type /OutputIntent
  /S /GTS_PDFA1
  /DestOutputProfile {icc_PDFA}
  /OutputConditionIdentifier (sRGB)
>> /PUT pdfmark
[{Catalog} <</OutputIntents [ {OutputIntent_PDFA} ]>> /PUT pdfmark
"""


def _own_folder() -> Path:
    folder = Path(tempfile.gettempdir()) / "issuebuilder-pdfa-resources"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _pdfa_definition() -> Path | None:
    for folder in _search_paths():
        for candidate in (folder / "PDFA_def.ps", folder.parent.parent / "lib" / "PDFA_def.ps"):
            if candidate.is_file():
                return candidate
    own = _own_folder() / "lib" / "PDFA_def.ps"
    own.parent.mkdir(exist_ok=True)
    if not own.is_file():
        own.write_text(_BUILT_IN_DEFINITION, encoding="latin-1")
    return own


def _generated_srgb() -> Path | None:
    """An sRGB profile made by Pillow (LittleCMS) when the system has none."""
    target = _own_folder() / "iccprofiles" / "srgb.icc"
    if target.is_file() and target.stat().st_size > 0:
        return target
    try:
        from PIL import ImageCms

        data = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    except Exception:
        return None
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return target


def _srgb_profile(definition: Path) -> Path | None:
    candidates = [
        definition.parent.parent / "iccprofiles" / "srgb.icc",
        definition.parent.parent / "iccprofiles" / "default_rgb.icc",
        Path("/usr/share/color/icc/colord/sRGB.icc"),
        Path("/usr/share/color/icc/sRGB.icc"),
        Path("/usr/local/share/color/icc/sRGB.icc"),
        Path("/System/Library/ColorSync/Profiles/sRGB Profile.icc"),
        Path("C:/Windows/System32/spool/drivers/color/sRGB Color Space Profile.icm"),
    ]
    candidates.extend(definition.parent.parent.glob("iccprofiles/*srgb*.icc"))
    found = next((path for path in candidates if path.is_file()), None)
    return found or _generated_srgb()


def pdfa_support() -> tuple[bool, str]:
    """Return (available, reason) for enabling PDF/A output in the UI."""
    if GHOSTSCRIPT.find() is None:
        return False, "PDF/A needs Ghostscript — not found"
    try:
        definition = _pdfa_definition()
    except Exception as error:
        return False, f"PDF/A support check failed: {error}"
    if definition is None:
        return False, "PDF/A needs Ghostscript's PDFA_def.ps — not found"
    profile = _srgb_profile(definition)
    if profile is None:
        return False, "PDF/A needs an sRGB ICC profile — not found"
    return True, "PDF/A is available"


def make_pdfa2b(source: Path, target: Path, title: str = "Journal issue") -> tuple[bool, str]:
    """Create a strict Ghostscript PDF/A-2b conversion when its resources exist.

    This does not replace independent conformance validation with veraPDF.
    """
    target.unlink(missing_ok=True)
    if GHOSTSCRIPT.find() is None:
        return False, "Ghostscript is not installed; PDF/A output was not made."
    try:
        definition = _pdfa_definition()
    except Exception as error:
        return False, f"Ghostscript's PDF/A support could not be checked: {error}"
    if definition is None:
        return False, "Ghostscript's PDFA_def.ps was not found; PDF/A output was not made."
    profile = _srgb_profile(definition)
    if profile is None:
        return False, "No sRGB ICC profile was found; install one before making PDF/A output."

    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(prefix="issuebuilder-pdfa-") as temporary:
            work = Path(temporary)
            script = definition.read_text(encoding="latin-1")
            profile_literal = str(profile.resolve()).replace("\\", "/")
            profile_literal = profile_literal.replace("(", "\\(").replace(")", "\\)")
            try:
                profile_literal.encode("latin-1")
            except UnicodeEncodeError:
                return False, "The sRGB profile path contains characters Ghostscript cannot read safely."
            script, substitutions = re.subn(
                r"(?m)^/ICCProfile\s+\([^\r\n]*\)",
                lambda _: f"/ICCProfile ({profile_literal})", script, count=1,
            )
            if substitutions != 1:
                return False, "Ghostscript's PDF/A definition file could not be prepared."
            def_file = work / "PDFA_def.ps"
            def_file.write_text(script, encoding="latin-1")
            plain_title = title.replace("\r", " ").replace("\n", " ")
            # Ghostscript 9.55 cannot write all Unicode docinfo strings into
            # XMP. Use a harmless ASCII placeholder during conversion, then
            # replace it in synchronized XMP and DocumentInfo metadata below.
            gs_title = plain_title.encode("ascii", errors="replace").decode("ascii")
            title_bytes = gs_title.encode("ascii")
            safe_title = "".join(f"\\{byte:03o}" for byte in title_bytes)
            metadata_file = work / "PDF_metadata.ps"
            metadata_file.write_text(f"[ /Title ({safe_title}) /DOCINFO pdfmark\n", encoding="latin-1")
            pdfa_source = work / "pdfa-input.pdf"
            with pikepdf.open(source) as pdf:
                for page in pdf.pages:
                    for annotation in page.obj.get("/Annots", []):
                        if annotation.get("/Subtype") != "/Popup":
                            annotation["/F"] = int(annotation.get("/F", 0)) | 4
                # The same Ghostscript stops at any other document detail it cannot write (Malayalam
                # names, a dash in the subject): these are taken out here and put back below.
                details = {key: str(pdf.docinfo[key]) for key in ("/Author", "/Subject", "/Keywords")
                           if key in pdf.docinfo}
                for key in list(pdf.docinfo.keys()):
                    try:
                        plain = str(pdf.docinfo[key]).isascii()
                    except Exception:
                        plain = False
                    if not plain:
                        del pdf.docinfo[key]
                pdf.save(pdfa_source)
            result = GHOSTSCRIPT.run([
                "-dPDFA=2", "-dBATCH", "-dNOPAUSE", "-dSAFER",
                "-dPDFACompatibilityPolicy=2", "-sDEVICE=pdfwrite",
                "-sColorConversionStrategy=RGB", f"-sOutputFile={target.resolve()}",
                f"--permit-file-read={profile.resolve()}", "-c", "/PreserveAnnotTypes [/Link] def",
                "-f", str(def_file), str(pdfa_source.resolve()), str(metadata_file),
            ], timeout=900, cwd=work)
        transcript = result.stdout + "\n" + result.stderr
        if result.returncode != 0 or "PDF/A processing aborted" in transcript \
                or "may not be a PDF/A file" in transcript or not target.is_file() or target.stat().st_size == 0:
            target.unlink(missing_ok=True)
            # Keep the interpreter's explanation. Older Ghostscript releases
            # print the useful /invalidfileaccess or PDF/A error before the
            # generic final "Unrecoverable error" line.
            detail = [line.strip() for line in transcript.splitlines() if line.strip()]
            summary = "\n".join(detail[-8:])[-1600:] if detail else "unknown error"
            return False, "Ghostscript could not create the PDF/A-2b file:\n" + summary
        metadata_target = target.with_name(target.stem + ".metadata.tmp.pdf")
        try:
            with pikepdf.open(target) as pdf:
                with pdf.open_metadata(set_pikepdf_as_editor=False) as metadata:
                    metadata["dc:title"] = plain_title
                    if details.get("/Author"):
                        metadata["dc:creator"] = [a.strip() for a in details["/Author"].split(";") if a.strip()]
                    if details.get("/Subject"):
                        metadata["dc:description"] = details["/Subject"]
                    if details.get("/Keywords"):
                        metadata["pdf:Keywords"] = details["/Keywords"]
                pdf.save(metadata_target)
            metadata_target.replace(target)
        finally:
            metadata_target.unlink(missing_ok=True)
        return True, "Created using Ghostscript's strict PDF/A-2b mode. Run veraPDF before relying on conformance."
    except Exception as error:
        target.unlink(missing_ok=True)
        return False, f"PDF/A-2b conversion failed: {error}"
