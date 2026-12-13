#!/usr/bin/env python3
import json
import os
import re
import subprocess
import time

HOME = os.path.expanduser("~")
LINK = os.path.join(HOME, "Pictures/Wallpapers/current_wallpaper")
THEME = os.path.join(HOME, ".config/hypr/scripts/md3_theme.py")
PALETTE = os.path.expanduser("~/.local/state/md3/colors.json")
SETTINGS = os.path.expanduser("~/.local/state/md3/settings.json")
POLL_SECONDS = 5.0

def file_signature(path):
    try:
        st = os.stat(path)
        return (os.path.realpath(path), st.st_mtime_ns, st.st_size)
    except OSError:
        return None

def link_image():
    try:
        if os.path.islink(LINK) and os.path.exists(LINK):
            return os.path.realpath(LINK)
    except OSError:
        pass
    return None

def swaybg_image():
    try:
        output = subprocess.check_output(
            ["pgrep", "-af", "^swaybg"], text=True, stderr=subprocess.DEVNULL
        )
    except subprocess.CalledProcessError:
        return None
    for line in output.splitlines():
        match = re.search(r"(?:^|\s)-i\s+(?:'([^']+)'|\"([^\"]+)\"|(\S+))", line)
        if match:
            candidate = next((x for x in match.groups() if x), None)
            if candidate and os.path.isfile(candidate):
                return os.path.realpath(candidate)
    return None

def palette_source():
    try:
        with open(PALETTE, "r", encoding="utf-8") as f:
            return json.load(f).get("_image")
    except Exception:
        return None

def custom_color_locked():
    try:
        with open(SETTINGS, "r", encoding="utf-8") as f:
            return json.load(f).get("source") == "seed"
    except Exception:
        return False

def apply(image):
    if not image or not os.path.isfile(image):
        return False
    result = subprocess.run(
        [THEME, "apply", image],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return result.returncode == 0

def main():
    os.makedirs(os.path.dirname(PALETTE), exist_ok=True)
    last_image = None
    last_signature = None

    while True:
        linked = link_image()
        external = swaybg_image()
        image = external or linked
        signature = file_signature(image) if image else None

        source = palette_source()
        changed = image != last_image or signature != last_signature
        needs_theme = source != image or not os.path.exists(PALETTE)

        if custom_color_locked():
            time.sleep(POLL_SECONDS)
            continue

        if image and (needs_theme or (changed and signature != last_signature)):
            if apply(image):
                last_image = image
                last_signature = signature
                time.sleep(3)
        else:
            last_image = image
            last_signature = signature

        time.sleep(POLL_SECONDS)

if __name__ == "__main__":
    main()
