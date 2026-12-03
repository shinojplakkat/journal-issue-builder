"""Built-in journal page design palettes."""

DESIGNS = {
    "classic": ("Humanities Classic", "#1F3A5F", "#B08D57", "#F4EFE6"),
    "contemporary": ("Contemporary Research", "#0F4C5C", "#E36414", "#F5F7F8"),
    "research": ("Two-column Research", "#003B71", "#00A3AD", "#EEF3F8"),
    "geometry": ("Modern Geometry", "#173B57", "#1F9AA5", "#EAF3F5"),
    "botanical": ("Humanities Botanical", "#34483A", "#8C6C46", "#F1F0E9"),
    "minimal": ("Minimal Monochrome", "#252525", "#777777", "#F1F1F1"),
    "colorblock": ("Color Block Research", "#4B327C", "#E5A93D", "#F2ECFA"),
}


def palette(journal):
    """Return validated primary, accent and pale colors for a journal."""
    _, default_primary, default_accent, pale = DESIGNS.get(
        journal.design_template, DESIGNS["classic"])
    primary = _valid_color(journal.design_primary_color, default_primary)
    accent = _valid_color(journal.design_accent_color, default_accent)
    return primary, accent, pale


def cover_colors(journal, cover):
    """Use journal template colors until an issue has its own custom cover colors."""
    primary, _accent, pale = palette(journal)
    front = str(cover.front_background or "").upper()
    back = str(cover.back_background or "").upper()
    if front == "#17324D":
        front = primary
    if back == "#F2EEE5":
        back = pale
    return front, back


def _valid_color(value, fallback):
    value = str(value or "").strip()
    if len(value) == 7 and value.startswith("#"):
        try:
            int(value[1:], 16)
            return value.upper()
        except ValueError:
            pass
    return fallback.upper()
