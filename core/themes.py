"""Per-user colour themes for the menus (sidebar) and the accent colour. Presets plus a custom choice.
Colours are validated as #rrggbb before they reach the page's CSS."""
import re

from django.utils.translation import gettext_lazy as _

# key -> (label, sidebar background, sidebar text, accent)
PRESETS = {
    "navy": (_("Navy (default)"), "#163a5a", "#cfd9e4", "#ffc107"),
    "green": (_("Green"), "#14532d", "#d1fae5", "#facc15"),
    "maroon": (_("Maroon"), "#5b1a24", "#f5d0d6", "#fbbf24"),
    "purple": (_("Purple"), "#3b1f63", "#e4d8f7", "#f59e0b"),
    "teal": (_("Teal"), "#0f4c5c", "#cdeff3", "#fb923c"),
    "graphite": (_("Graphite"), "#1f2937", "#d1d5db", "#38bdf8"),
    "light": (_("Light menu"), "#ffffff", "#344054", "#1f4e79"),
}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


def valid(c):
    return bool(c) and bool(HEX.match(c))


def colours(pref):
    """-> (background, text, accent) for a UserPreference (None = default navy)."""
    base = PRESETS["navy"][1:]
    if pref is None:
        return base
    if pref.palette == "custom":
        bg, tx, ac = pref.side_bg, pref.side_text, pref.accent
        return (bg if valid(bg) else base[0], tx if valid(tx) else base[1], ac if valid(ac) else base[2])
    return PRESETS.get(pref.palette, PRESETS["navy"])[1:]


def css(pref):
    bg, tx, ac = colours(pref)
    return (f":root,[data-bs-theme=dark]{{--side-bg:{bg};--side-text:{tx};--side-accent:{ac}}}")
