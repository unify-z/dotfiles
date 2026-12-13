#!/usr/bin/env python3
import sys
import os
import json
import subprocess

STACK_FILE = os.path.expanduser("~/.local/state/hypr/window_stash.txt")
WORKSPACE_STASH = "88"

IGNORE_CLASSES = {
    "explorer.exe",
    "gameviewer.exe",
    "gameviewer",
    "uur",
}

ICON_MAP = {
    "google-chrome": "",
    "chrome": "",
    "firefox": "",
    "chromium": "",
    "microsoft-edge": "󰇩",
    "edge": "󰇩",
    "com.mitchellh.ghostty": "",
    "ghostty": "",
    "alacritty": "",
    "kitty": "",
    "foot": "",
    "org.kde.dolphin": "",
    "dolphin": "",
    "nautilus": "",
    "thunar": "",
    "code": "󰨞",
    "vscodium": "󰨞",
    "neovim": "",
    "nvim": "",
    "linuxqq": "󰭹",
    "qq": "󰭹",
    "wechat": "󰭹",
    "weixin": "󰭹",
    "steam": "",
    "spotify": "",
    "mpv": "",
    "netease-cloud-music": "",
    "obsidian": "󰠮",
    "telegram": "",
    "discord": "󰙯",
}

def get_icon(cls_name):
    low = cls_name.lower()
    if low in ICON_MAP:
        return ICON_MAP[low]
    for k, v in ICON_MAP.items():
        if k in low:
            return v
    if "term" in low:
        return ""
    if "code" in low or "edit" in low:
        return "󰨞"
    if "chat" in low or "msg" in low:
        return "󰭹"
    return ""

def run_hyprctl(args):
    try:
        res = subprocess.run(["hyprctl", "-j"] + args, capture_output=True, text=True, check=True)
        return json.loads(res.stdout)
    except Exception:
        return None

def dispatch_lua(lua_expr):
    res = subprocess.run(["hyprctl", "dispatch", lua_expr], capture_output=True, text=True)
    if res.returncode != 0:
        subprocess.run(["hyprctl", "repl", f"return hl.dispatch({lua_expr})"], capture_output=True)

def signal_waybar():
    subprocess.run(["pkill", "-RTMIN+8", "waybar"], capture_output=True)

def read_stack():
    if not os.path.exists(STACK_FILE):
        return []
    try:
        with open(STACK_FILE, "r", encoding="utf-8") as f:
            return [line.strip() for line in f if line.strip()]
    except Exception:
        return []

def write_stack(stack):
    os.makedirs(os.path.dirname(STACK_FILE), exist_ok=True)
    with open(STACK_FILE, "w", encoding="utf-8") as f:
        for item in stack:
            f.write(item + "\n")

def hide_active():
    win = run_hyprctl(["activewindow"])
    if not win:
        return
    addr = win.get("address")
    if not addr or addr == "0x0":
        return

    cls_name = win.get("class", "").lower()
    if cls_name in IGNORE_CLASSES:
        return

    ws = str(win.get("workspace", {}).get("id", ""))
    ws_name = str(win.get("workspace", {}).get("name", ""))
    if ws == WORKSPACE_STASH or ws_name == WORKSPACE_STASH or ws_name.startswith("special:"):
        return

    stack = read_stack()
    if addr in stack:
        stack.remove(addr)
    stack.append(addr)
    write_stack(stack)

    dispatch_lua(f'hl.dsp.window.move({{ window = "address:{addr}", workspace = "{WORKSPACE_STASH}", follow = false }})')
    signal_waybar()

def show_last():
    stack = read_stack()

    clients = run_hyprctl(["clients"]) or []
    client_dict = {c.get("address"): c for c in clients}

    curr_ws = run_hyprctl(["activeworkspace"])
    target_ws = str(curr_ws.get("id", "1")) if curr_ws else "1"
    target_ws_name = str(curr_ws.get("name", "")) if curr_ws else ""
    if target_ws == WORKSPACE_STASH or target_ws_name == WORKSPACE_STASH or target_ws_name.startswith("special:"):
        target_ws = "1"

    found_addr = None
    while stack:
        candidate = stack.pop()
        if candidate in client_dict:
            found_addr = candidate
            break

    if not found_addr:
        stashed = [
            c for c in clients
            if (str(c.get("workspace", {}).get("id")) == WORKSPACE_STASH
                or c.get("workspace", {}).get("name") == WORKSPACE_STASH)
            and c.get("class", "").lower() not in IGNORE_CLASSES
        ]
        if stashed:
            found_addr = stashed[-1].get("address")

    write_stack(stack)

    if found_addr:
        dispatch_lua(f'hl.dsp.window.move({{ window = "address:{found_addr}", workspace = "{target_ws}", follow = false }})')
        dispatch_lua(f'hl.dsp.focus({{ window = "address:{found_addr}" }})')
        signal_waybar()

def status():
    clients = run_hyprctl(["clients"]) or []
    stashed_clients = [
        c for c in clients
        if (str(c.get("workspace", {}).get("id")) == WORKSPACE_STASH
            or c.get("workspace", {}).get("name") == WORKSPACE_STASH)
        and c.get("class", "").lower() not in IGNORE_CLASSES
    ]

    stack = read_stack()
    ordered_clients = []
    client_dict = {c.get("address"): c for c in stashed_clients}

    for addr in reversed(stack):
        if addr in client_dict:
            ordered_clients.append(client_dict[addr])
            del client_dict[addr]
    for c in client_dict.values():
        ordered_clients.append(c)

    count = len(ordered_clients)
    if count == 0:
        print(json.dumps({
            "text": "",
            "alt": "empty",
            "tooltip": "收纳栈为空 (按 Super+S 收纳当前活动窗口)",
            "class": "empty"
        }, ensure_ascii=False), flush=True)
        return

    icons = [get_icon(c.get("class", "")) for c in ordered_clients]
    icon_str = " ".join(icons[:6])
    if len(icons) > 6:
        icon_str += " …"

    tooltip_lines = [f"󱂬 后台收纳栈 ({count} 个应用，后进先出，点击或 Super+Shift+S 取回):"]
    for i, c in enumerate(ordered_clients, 1):
        cls_name = c.get("class", "")
        title = c.get("title", "")
        if len(title) > 30:
            title = title[:29] + "…"
        tooltip_lines.append(f"{i}. [{cls_name}] {title}")

    print(json.dumps({
        "text": f"󱂬 [ {icon_str} ] ({count})",
        "alt": "stashed",
        "tooltip": "\n".join(tooltip_lines),
        "class": "stashed"
    }, ensure_ascii=False), flush=True)

def main():
    if len(sys.argv) < 2:
        print("Usage: stash_window.py [hide|show|status]")
        return
    cmd = sys.argv[1].lower()
    if cmd in ("hide", "h"):
        hide_active()
    elif cmd in ("show", "s", "pop"):
        show_last()
    elif cmd in ("status", "info"):
        status()

if __name__ == "__main__":
    main()
