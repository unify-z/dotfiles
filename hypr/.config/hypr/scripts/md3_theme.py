#!/usr/bin/env python3
import fcntl
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import md3_tokens

HOME = os.path.expanduser("~")
WALLPAPER_LINK = os.path.join(HOME, "Pictures/Wallpapers/current_wallpaper")
OUTPUT_CSS = os.path.join(HOME, ".config/waybar/mdui-dynamic.css")
STATE_DIR = os.path.dirname(md3_tokens.PALETTE_PATH)

SCHEMES = {
    "scheme-tonal-spot": "Tonal Spot（默认，柔和）",
    "scheme-vibrant": "Vibrant（高饱和）",
    "scheme-expressive": "Expressive（活跃）",
    "scheme-fidelity": "Fidelity（贴近源色）",
    "scheme-content": "Content（内容取色）",
    "scheme-monochrome": "Monochrome（单色）",
    "scheme-neutral": "Neutral（中性）",
    "scheme-rainbow": "Rainbow（彩虹）",
    "scheme-fruit-salad": "Fruit Salad（多彩）",
    "scheme-smart": "Smart（智能）",
}

def find_wallpaper(arg=None):
    if arg and os.path.isfile(os.path.expanduser(arg)):
        return os.path.realpath(os.path.expanduser(arg))
    if os.path.islink(WALLPAPER_LINK) and os.path.exists(WALLPAPER_LINK):
        return os.path.realpath(WALLPAPER_LINK)
    saved = md3_tokens.load_settings().get("wallpaper")
    if saved and os.path.isfile(saved):
        return saved
    return None

def waybar_pids():
    out = subprocess.run(["pgrep", "-x", "waybar"], capture_output=True, text=True).stdout
    return [int(p) for p in out.split() if p.isdigit()]

def process_age(pid):
    try:
        out = subprocess.run(["ps", "-o", "etimes=", "-p", str(pid)], capture_output=True, text=True).stdout
        return int(out.strip())
    except Exception:
        return 999

LAST_RELOAD = os.path.join(STATE_DIR, "last_reload.css")

def colors_changed():
    try:
        with open(LAST_RELOAD, "r", encoding="utf-8") as f:
            previous = f.read()
        with open(OUTPUT_CSS, "r", encoding="utf-8") as f:
            current = f.read()
        strip = lambda text: "\n".join(l for l in text.splitlines() if not l.startswith(" * "))
        return strip(previous) != strip(current)
    except OSError:
        return True

def mark_reloaded():
    try:
        with open(OUTPUT_CSS, "r", encoding="utf-8") as src, open(LAST_RELOAD, "w", encoding="utf-8") as dst:
            dst.write(src.read())
    except OSError:
        pass

def reload_waybar():
    if not waybar_pids():
        return
    if not colors_changed():
        return
    if any(process_age(p) < 3 for p in waybar_pids()):
        time.sleep(4)
    subprocess.run(["systemctl", "--user", "reset-failed", "waybar.service"], capture_output=True)
    if subprocess.run(["systemctl", "--user", "is-active", "--quiet", "waybar.service"]).returncode == 0:
        subprocess.run(["systemctl", "--user", "reload", "waybar.service"], capture_output=True)
    else:
        subprocess.run(["pkill", "-SIGUSR2", "waybar"], capture_output=True)
    mark_reloaded()

def acquire_lock():
    os.makedirs(STATE_DIR, exist_ok=True)
    handle = open(os.path.join(STATE_DIR, "apply.lock"), "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        handle.close()
        return None
    return handle

def build_command(settings, image=None):
    mode = "light" if settings.get("variant") == "light" else "dark"
    scheme = settings.get("scheme") or "scheme-tonal-spot"
    contrast = float(settings.get("contrast") or 0.0)

    if settings.get("source") == "seed" and settings.get("seed"):
        cmd = ["matugen", "color", "-m", mode, "hex", settings["seed"], "--type", scheme]
    else:
        if not image:
            return None
        cmd = [
            "matugen", "image", image,
            "-m", mode,
            "--type", scheme,
            "--source-color-index", "0",
        ]

    if abs(contrast) > 0.001:
        cmd += ["--contrast", str(contrast)]
    cmd += ["--quiet"]
    return cmd

def run_matugen(cmd):
    os.makedirs(STATE_DIR, exist_ok=True)
    res = subprocess.run(cmd, capture_output=True, text=True)
    return res.returncode == 0, (res.stderr or "").strip()

def render_css():
    t = md3_tokens.tokens()
    settings = md3_tokens.load_settings()
    source = settings.get("seed") if settings.get("source") == "seed" else (t.get("_source") or "unknown")
    header = (
        "/* ============================================================\n"
        " * 自动生成，请勿手动修改 —— md3_theme.py + matugen\n"
        " * 来源: {}\n"
        " * 方案: {} / {}\n"
        " * ============================================================ */\n"
    ).format(source, settings.get("scheme"), settings.get("variant"))
    return header + md3_tokens.css_variables(t) + "\n"

def write_css():
    os.makedirs(os.path.dirname(OUTPUT_CSS), exist_ok=True)
    with open(OUTPUT_CSS, "w", encoding="utf-8") as f:
        f.write(render_css())

def generate(settings, image=None, allow_custom=True):
    if allow_custom and settings.get("source") == "seed" and settings.get("seed"):
        image = None
    elif settings.get("source") != "seed" and not image:
        image = find_wallpaper()

    cmd = build_command(settings, image)
    if not cmd:
        print("没有可用的壁纸或种子色")
        return 1

    ok, err = run_matugen(cmd)
    if not ok:
        print("matugen 失败: {}".format(err.splitlines()[-1] if err else "unknown"))
        if not os.path.exists(OUTPUT_CSS):
            write_css()
        return 1

    write_css()
    reload_waybar()
    return 0

def apply_settings_change(settings):
    lock = acquire_lock()
    if lock is None:
        return 0
    try:
        md3_tokens.save_settings(settings)
        return generate(settings)
    finally:
        lock.close()

def print_status():
    settings = md3_tokens.load_settings()
    palette = md3_tokens.load()
    print("source   : {}".format(settings.get("source")))
    print("seed     : {}".format(settings.get("seed") or "-"))
    print("scheme   : {}".format(settings.get("scheme")))
    print("variant  : {}".format(settings.get("variant")))
    print("contrast : {}".format(settings.get("contrast")))
    print("wallpaper: {}".format(settings.get("wallpaper") or "-"))
    print("overrides: {}".format(settings.get("overrides") or "-"))
    print("palette  : primary={} surface={} mode={}".format(
        palette.get("primary"), palette.get("surface"), palette.get("_mode")))
    return 0

def edit_settings():
    path = md3_tokens.SETTINGS_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        md3_tokens.save_settings(md3_tokens.load_settings())
    editor = os.environ.get("EDITOR") or "nano"
    subprocess.run([editor, path])
    return apply_settings_change(md3_tokens.load_settings())

def main():
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    if cmd == "edit":
        return edit_settings()
    settings = md3_tokens.load_settings()

    if cmd == "css":
        sys.stdout.write(render_css())
        return 0

    if cmd == "palette":
        import json
        print(json.dumps(md3_tokens.tokens(), indent=2, ensure_ascii=False))
        return 0

    if cmd == "status":
        return print_status()

    if cmd == "apply":
        image = find_wallpaper(args[1] if len(args) > 1 else None)
        if image:
            settings["wallpaper"] = image
        return apply_settings_change(settings)

    if cmd == "seed":
        if len(args) < 2 or not args[1].lstrip("#").strip():
            print("用法: md3_theme.py seed \"#ff5722\"")
            return 1
        seed = args[1].strip()
        if not seed.startswith("#"):
            seed = "#" + seed
        settings["source"] = "seed"
        settings["seed"] = seed
        return apply_settings_change(settings)

    if cmd == "scheme":
        if len(args) < 2 or args[1] not in SCHEMES:
            print("可用方案:")
            for key, desc in SCHEMES.items():
                print("  {:20} {}".format(key, desc))
            return 1
        settings["scheme"] = args[1]
        return apply_settings_change(settings)

    if cmd in ("variant", "mode"):
        value = args[1] if len(args) > 1 else "dark"
        if value not in ("dark", "light"):
            print("用法: md3_theme.py variant dark|light")
            return 1
        settings["variant"] = value
        return apply_settings_change(settings)

    if cmd == "contrast":
        try:
            value = float(args[1])
        except (IndexError, ValueError):
            print("用法: md3_theme.py contrast -1.0 ~ 1.0")
            return 1
        settings["contrast"] = max(-1.0, min(1.0, value))
        return apply_settings_change(settings)

    if cmd in ("override", "unoverride"):
        if cmd == "unoverride":
            if len(args) < 2:
                print("用法: md3_theme.py unoverride primary")
                return 1
            settings["overrides"].pop(args[1], None)
            return apply_settings_change(settings)
        if len(args) < 3 or not args[1] or not args[2].startswith("#"):
            print("用法: md3_theme.py override primary \"#112233\"")
            return 1
        settings["overrides"][args[1]] = args[2]
        return apply_settings_change(settings)

    if cmd == "reset":
        settings = dict(md3_tokens.DEFAULT_SETTINGS)
        settings["overrides"] = {}
        settings["wallpaper"] = find_wallpaper() or ""
        return apply_settings_change(settings)

    print(__doc__)
    return 1

if __name__ == "__main__":
    sys.exit(main())
