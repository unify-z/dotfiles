#!/usr/bin/env python3
import json
import os

PALETTE_PATH = os.path.expanduser("~/.local/state/md3/colors.json")
SETTINGS_PATH = os.path.expanduser("~/.local/state/md3/settings.json")

DEFAULT_SETTINGS = {
    "source": "wallpaper",
    "seed": "",
    "scheme": "scheme-tonal-spot",
    "variant": "dark",
    "contrast": 0.0,
    "wallpaper": "",
    "overrides": {},
}

def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    settings["overrides"] = {}
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
        for key in DEFAULT_SETTINGS:
            if key in data:
                settings[key] = data[key]
        if not isinstance(settings.get("overrides"), dict):
            settings["overrides"] = {}
    except Exception:
        pass
    return settings

def save_settings(settings):
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2, ensure_ascii=False)
        f.write("\n")

def theme_mtime():
    stamps = []
    for path in (PALETTE_PATH, SETTINGS_PATH):
        try:
            stamps.append(os.path.getmtime(path))
        except OSError:
            pass
    return max(stamps) if stamps else 0

FALLBACK = {
    "primary": "#d0bcff",
    "on_primary": "#371e73",
    "primary_container": "#4f378b",
    "on_primary_container": "#eaddff",
    "inverse_primary": "#6750a4",
    "secondary": "#ccc2dc",
    "on_secondary": "#332d41",
    "secondary_container": "#4a4458",
    "on_secondary_container": "#e8def8",
    "tertiary": "#efb8c8",
    "on_tertiary": "#492532",
    "tertiary_container": "#633b48",
    "on_tertiary_container": "#ffd8e4",
    "error": "#f2b8b5",
    "on_error": "#601410",
    "error_container": "#8c1d18",
    "on_error_container": "#f9dedc",
    "background": "#141218",
    "on_background": "#e6e1e5",
    "surface": "#141218",
    "on_surface": "#e6e1e5",
    "surface_variant": "#49454f",
    "on_surface_variant": "#cac4d0",
    "surface_dim": "#141218",
    "surface_bright": "#3b383e",
    "surface_container_lowest": "#0f0d13",
    "surface_container_low": "#1d1b20",
    "surface_container": "#211f26",
    "surface_container_high": "#2b2930",
    "surface_container_highest": "#36343b",
    "outline": "#938f99",
    "outline_variant": "#444746",
    "inverse_surface": "#e6e1e5",
    "inverse_on_surface": "#313033",
    "shadow": "#000000",
    "scrim": "#000000",
    "surface_tint": "#d0bcff",
}

def to_rgb(color):
    c = color.strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)

def to_hex(rgb):
    return "#{:02x}{:02x}{:02x}".format(*[max(0, min(255, round(v))) for v in rgb])

def blend(base, overlay, ratio):
    b, o = to_rgb(base), to_rgb(overlay)
    return to_hex(tuple(b[i] * (1 - ratio) + o[i] * ratio for i in range(3)))

def with_alpha(color, alpha):
    r, g, b = to_rgb(color)
    return "rgba({}, {}, {}, {:.2f})".format(r, g, b, alpha)

def load(force=False):
    data = {}
    try:
        with open(PALETTE_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = {}

    palette = {}
    for role, hexv in FALLBACK.items():
        v = data.get(role)
        palette[role] = v if isinstance(v, str) and v.startswith("#") else hexv

    overrides = load_settings().get("overrides") or {}
    for role, value in overrides.items():
        if role in palette and isinstance(value, str) and value.startswith("#"):
            palette[role] = value

    palette["_source"] = data.get("_image", "")
    palette["_mode"] = data.get("_mode", "dark")
    return palette

def derived(t):
    d = dict(t)
    d["chip_hover"] = blend(t["surface_container_highest"], t["on_surface"], 0.08)
    d["primary_hover"] = blend(t["primary"], t["on_primary"], 0.08)
    d["secondary_container_hover"] = blend(t["secondary_container"], t["on_secondary_container"], 0.08)
    d["primary_container_hover"] = blend(t["primary_container"], t["on_primary_container"], 0.08)
    d["tertiary_container_hover"] = blend(t["tertiary_container"], t["on_tertiary_container"], 0.08)
    d["error_container_hover"] = blend(t["error_container"], t["on_error_container"], 0.08)
    d["surface_hover"] = blend(t["surface_container"], t["on_surface"], 0.08)
    d["bar_glass"] = with_alpha(t["surface_container"], 0.62)
    d["panel_glass"] = with_alpha(t["surface_container"], 0.78)
    d["chip_glass"] = with_alpha(t["surface_container_highest"], 0.92)
    d["hint_glass"] = with_alpha(t["surface_variant"], 0.55)
    d["border_soft"] = with_alpha(t["outline_variant"], 0.55)
    d["scrim_soft"] = "rgba(0, 0, 0, 0.35)"
    d["state_hover"] = with_alpha(t["on_surface"], 0.08)
    d["state_pressed"] = with_alpha(t["on_surface"], 0.12)
    return d

def tokens():
    return derived(load())

CSS_TOKEN_ORDER = [
    "primary", "on_primary", "primary_container", "on_primary_container", "inverse_primary",
    "secondary", "on_secondary", "secondary_container", "on_secondary_container",
    "tertiary", "on_tertiary", "tertiary_container", "on_tertiary_container",
    "error", "on_error", "error_container", "on_error_container",
    "background", "on_background", "surface", "on_surface",
    "surface_variant", "on_surface_variant",
    "surface_dim", "surface_bright",
    "surface_container_lowest", "surface_container_low", "surface_container",
    "surface_container_high", "surface_container_highest",
    "outline", "outline_variant", "inverse_surface", "inverse_on_surface",
    "shadow", "scrim", "surface_tint",
]

def css_variables(t=None):
    t = t or tokens()
    order = CSS_TOKEN_ORDER + [
        "chip_hover", "primary_hover", "secondary_container_hover", "primary_container_hover",
        "tertiary_container_hover", "error_container_hover", "surface_hover",
        "state_hover", "state_pressed",
    ]
    lines = []
    for role in order:
        if role in t:
            lines.append("@define-color md-{} {};".format(role.replace("_", "-"), t[role]))
    return "\n".join(lines)

if __name__ == "__main__":
    import sys

    t = tokens()
    if len(sys.argv) > 1 and sys.argv[1] == "json":
        print(json.dumps(t, indent=2, ensure_ascii=False))
    else:
        print(css_variables(t))
