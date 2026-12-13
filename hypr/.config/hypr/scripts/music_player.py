#!/usr/bin/env python3
import os
import sys
import json
import socket
import unicodedata
import urllib.parse
import urllib.request
import subprocess
import threading
import hashlib
from typing import Dict, Any

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import md3_tokens

MUSIC_CSS_PATH = os.path.join(BASE_DIR, "ui", "music_md3.css")

def build_css():
    try:
        with open(MUSIC_CSS_PATH, "r", encoding="utf-8") as f:
            components = f.read()
    except OSError:
        components = ""
    return md3_tokens.css_variables() + "\n" + components

def palette_mtime():
    return md3_tokens.theme_mtime()

UID = os.getuid()
RUNDIR = f"/run/user/{UID}"
SOCK_PATH = os.path.join(RUNDIR, "hypr_music_popup.sock")
ART_CACHE_DIR = os.path.join(RUNDIR, "music_art_cache")
os.makedirs(ART_CACHE_DIR, exist_ok=True)

ICONS = {
    "play": "󰐊",
    "pause": "󰏤",
    "prev": "󰒮",
    "next": "󰒭",
    "music": "󰎆",
    "vol_high": "󰕾",
    "vol_low": "󰕿",
    "vol_mute": "󰝟",
    "close": "󰅖",
}

def get_cursor_pos():
    try:
        out = subprocess.check_output(
            ["hyprctl", "cursorpos"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        parts = [int(p.strip()) for p in out.split(",") if p.strip().isdigit()]
        if len(parts) >= 2:
            return parts[0], parts[1]
    except Exception:
        pass
    return None, None

def get_music_info() -> Dict[str, Any]:
    try:
        status = subprocess.check_output(
            ["playerctl", "status"], text=True, stderr=subprocess.DEVNULL
        ).strip()
    except Exception:
        return {"active": False, "status": "Stopped"}

    if not status or status.lower() == "stopped":
        return {"active": False, "status": "Stopped"}

    try:
        meta_raw = subprocess.check_output(
            [
                "playerctl",
                "metadata",
                "--format",
                "{{status}}~~~{{title}}~~~{{artist}}~~~{{album}}~~~{{mpris:artUrl}}~~~{{mpris:length}}~~~{{playerName}}",
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        parts = meta_raw.split("~~~")
        status = parts[0] if len(parts) > 0 else "Stopped"
        title = parts[1] if len(parts) > 1 and parts[1] else "未知歌曲"
        artist = parts[2] if len(parts) > 2 and parts[2] else "未知艺术家"
        album = parts[3] if len(parts) > 3 and parts[3] else ""
        art_url = parts[4] if len(parts) > 4 else ""
        length_us = int(parts[5]) if len(parts) > 5 and parts[5].isdigit() else 0
        player = parts[6] if len(parts) > 6 and parts[6] else "Media Player"
    except Exception:
        title, artist, album, art_url, length_us, player = (
            "音乐",
            "",
            "",
            "",
            0,
            "Media Player",
        )

    pos_sec = 0.0
    try:
        pos_raw = subprocess.check_output(
            ["playerctl", "position"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        pos_sec = float(pos_raw)
    except Exception:
        pos_sec = 0.0

    vol_percent = 100
    try:
        vol_raw = subprocess.check_output(
            ["playerctl", "volume"], text=True, stderr=subprocess.DEVNULL
        ).strip()
        vol_percent = int(round(float(vol_raw) * 100))
    except Exception:
        vol_percent = 100

    duration_sec = int(length_us / 1_000_000) if length_us > 0 else 0

    return {
        "active": True,
        "status": status,
        "title": title,
        "artist": artist,
        "album": album,
        "art_url": art_url,
        "position": pos_sec,
        "duration": duration_sec,
        "volume": vol_percent,
        "player": player,
    }

def format_seconds(seconds: float) -> str:
    s = int(seconds)
    m = s // 60
    sec = s % 60
    return f"{m:02d}:{sec:02d}"

def _truncate_display_width(text: str, max_cols: int = 16) -> str:
    total = sum(2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1 for ch in text)
    if total <= max_cols:
        return text
    width = 0
    out = []
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1
        if width + w > max_cols - 1:
            break
        out.append(ch)
        width += w
    return "".join(out) + "…"


def get_waybar_status_json() -> str:
    info = get_music_info()
    if not info.get("active") or info.get("status") == "Stopped":
        return json.dumps({"text": "", "alt": "stopped", "class": "empty"})

    status = info["status"]
    icon = ICONS["play"] if status == "Playing" else ICONS["pause"]
    title = info["title"]
    artist = info["artist"]

    display_text = f"{title}"
    if artist:
        display_text += f" - {artist}"
    display_text = _truncate_display_width(display_text, 14)

    text = f"{icon} {display_text}"
    tooltip_lines = [
        f"<b>{title}</b>",
        f"艺术家: {artist}" if artist else "",
        f"专辑: {info['album']}" if info['album'] else "",
        f"状态: {'正在播放' if status == 'Playing' else '已暂停'}",
        "",
        "󰐊 左键: 展开/收起播放卡片",
        "󰒭 右键: 下一首  |  󰒮 中键: 上一首",
        "󰕾 滚轮: 调节音量",
    ]
    tooltip = "\n".join([line for line in tooltip_lines if line is not None])

    css_class = "playing" if status == "Playing" else "paused"
    return json.dumps({"text": text, "tooltip": tooltip, "class": css_class})

def run_gui_daemon(start_visible: bool = False, initial_pos=None):
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("Gdk", "3.0")
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import Gtk, Gdk, GdkPixbuf, GLib, GtkLayerShell

    css_data = build_css().encode("utf-8")

    style_provider = Gtk.CssProvider()
    style_provider.load_from_data(css_data)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        style_provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )

    class MusicPlayerPopup:
        def __init__(self):
            self.is_visible = False
            self.updating_ui = False
            self.seeking = False
            self.vol_timer_id = None
            self.current_art_url = ""
            self.current_info = {}
            self._theme_mtime = palette_mtime()

            self.bg_win = Gtk.Window(name="music-bg")
            GtkLayerShell.init_for_window(self.bg_win)
            GtkLayerShell.set_layer(self.bg_win, GtkLayerShell.Layer.TOP)
            for edge in [
                GtkLayerShell.Edge.TOP,
                GtkLayerShell.Edge.BOTTOM,
                GtkLayerShell.Edge.LEFT,
                GtkLayerShell.Edge.RIGHT,
            ]:
                GtkLayerShell.set_anchor(self.bg_win, edge, True)
            self.bg_win.connect("button-press-event", lambda w, e: self.hide())

            self.win = Gtk.Window(name="music-popup-window")
            GtkLayerShell.init_for_window(self.win)
            GtkLayerShell.set_layer(self.win, GtkLayerShell.Layer.TOP)
            GtkLayerShell.set_namespace(self.win, "music-popup")
            GtkLayerShell.set_anchor(self.win, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_anchor(self.win, GtkLayerShell.Edge.LEFT, True)
            GtkLayerShell.set_margin(self.win, GtkLayerShell.Edge.TOP, 32)
            GtkLayerShell.set_margin(self.win, GtkLayerShell.Edge.LEFT, 110)
            GtkLayerShell.set_keyboard_mode(
                self.win, GtkLayerShell.KeyboardMode.ON_DEMAND
            )

            self.win.connect("key-press-event", self.on_key_press)

            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            card.get_style_context().add_class("music-card")
            card.set_size_request(280, -1)

            top_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)

            self.img_cover = Gtk.Image()
            self.img_cover.get_style_context().add_class("cover-img")
            self.box_placeholder = Gtk.Box(
                orientation=Gtk.Orientation.VERTICAL, spacing=0
            )
            self.box_placeholder.get_style_context().add_class("cover-placeholder")
            lbl_ph = Gtk.Label(label=ICONS["music"])
            lbl_ph.set_valign(Gtk.Align.CENTER)
            lbl_ph.set_halign(Gtk.Align.CENTER)
            self.box_placeholder.pack_start(lbl_ph, True, True, 0)

            self.cover_stack = Gtk.Stack()
            self.cover_stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
            self.cover_stack.add_named(self.img_cover, "image")
            self.cover_stack.add_named(self.box_placeholder, "placeholder")
            self.cover_stack.set_visible_child_name("placeholder")
            top_box.pack_start(self.cover_stack, False, False, 0)

            info_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            info_vbox.set_valign(Gtk.Align.CENTER)

            self.lbl_title = Gtk.Label(label="暂无播放", xalign=0)
            self.lbl_title.get_style_context().add_class("track-title")
            self.lbl_title.set_ellipsize(3)
            self.lbl_title.set_max_width_chars(15)

            self.lbl_artist = Gtk.Label(label="", xalign=0)
            self.lbl_artist.get_style_context().add_class("track-artist")
            self.lbl_artist.set_ellipsize(3)
            self.lbl_artist.set_max_width_chars(17)

            info_vbox.pack_start(self.lbl_title, False, False, 0)
            info_vbox.pack_start(self.lbl_artist, False, False, 0)
            top_box.pack_start(info_vbox, True, True, 0)

            btn_close = Gtk.Button(label=ICONS["close"])
            btn_close.set_tooltip_text("关闭 (Esc)")
            btn_close.get_style_context().add_class("btn-close")
            btn_close.set_valign(Gtk.Align.START)
            btn_close.connect("clicked", lambda b: self.hide())
            top_box.pack_end(btn_close, False, False, 0)

            card.pack_start(top_box, False, False, 0)

            prog_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            self.scale_progress = Gtk.Scale.new_with_range(
                Gtk.Orientation.HORIZONTAL, 0, 100, 1
            )
            self.scale_progress.set_draw_value(False)
            self.scale_progress.connect("change-value", self.on_progress_change_value)
            prog_vbox.pack_start(self.scale_progress, False, False, 0)

            time_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
            self.lbl_cur_time = Gtk.Label(label="00:00", xalign=0)
            self.lbl_cur_time.get_style_context().add_class("time-lbl")
            self.lbl_total_time = Gtk.Label(label="00:00", xalign=1)
            self.lbl_total_time.get_style_context().add_class("time-lbl")
            time_box.pack_start(self.lbl_cur_time, False, False, 0)
            time_box.pack_end(self.lbl_total_time, False, False, 0)
            prog_vbox.pack_start(time_box, False, False, 0)

            card.pack_start(prog_vbox, False, False, 0)

            bottom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            bottom_row.set_margin_top(2)

            btn_prev = Gtk.Button(label=ICONS["prev"])
            btn_prev.set_tooltip_text("上一首")
            btn_prev.get_style_context().add_class("ctrl-btn")
            btn_prev.connect("clicked", self.on_prev_clicked)
            bottom_row.pack_start(btn_prev, False, False, 0)

            self.btn_play = Gtk.Button(label=ICONS["play"])
            self.btn_play.set_tooltip_text("播放 / 暂停 (Space)")
            self.btn_play.get_style_context().add_class("ctrl-btn-play")
            self.btn_play.connect("clicked", self.on_play_pause_clicked)
            bottom_row.pack_start(self.btn_play, False, False, 0)

            btn_next = Gtk.Button(label=ICONS["next"])
            btn_next.set_tooltip_text("下一首")
            btn_next.get_style_context().add_class("ctrl-btn")
            btn_next.connect("clicked", self.on_next_clicked)
            bottom_row.pack_start(btn_next, False, False, 0)

            vol_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            vol_box.get_style_context().add_class("vol-box")

            self.btn_vol_icon = Gtk.Button(label=ICONS["vol_high"])
            self.btn_vol_icon.set_tooltip_text("静音 / 恢复")
            self.btn_vol_icon.get_style_context().add_class("vol-icon-btn")
            self.btn_vol_icon.connect("clicked", self.on_vol_icon_clicked)
            vol_box.pack_start(self.btn_vol_icon, False, False, 0)

            self.scale_vol = Gtk.Scale.new_with_range(
                Gtk.Orientation.HORIZONTAL, 0, 100, 2
            )
            self.scale_vol.set_draw_value(False)
            self.scale_vol.set_size_request(60, -1)
            self.scale_vol.connect("value-changed", self.on_volume_changed)
            vol_box.pack_start(self.scale_vol, True, True, 0)

            bottom_row.pack_end(vol_box, False, False, 0)

            card.pack_start(bottom_row, False, False, 0)

            self.win.add(card)

            GLib.timeout_add(1000, self.on_timer_tick)
            GLib.timeout_add_seconds(3, self.check_theme)

        def on_key_press(self, widget, event):
            if event.keyval == Gdk.KEY_Escape:
                self.hide()
                return True
            if event.keyval == Gdk.KEY_space:
                self.on_play_pause_clicked(None)
                return True
            return False

        def refresh_state(self):
            info = get_music_info()
            self.current_info = info
            self.updating_ui = True
            try:
                if not info.get("active"):
                    self.lbl_title.set_text("暂无播放")
                    self.lbl_artist.set_text("")
                    self.btn_play.set_label(ICONS["play"])
                    self.cover_stack.set_visible_child_name("placeholder")
                    self.scale_progress.set_range(0, 1)
                    self.scale_progress.set_value(0)
                    self.lbl_cur_time.set_text("00:00")
                    self.lbl_total_time.set_text("00:00")
                    return

                self.lbl_title.set_text(info["title"])
                self.lbl_artist.set_text(info["artist"])

                status = info["status"]
                self.btn_play.set_label(
                    ICONS["pause"] if status == "Playing" else ICONS["play"]
                )

                dur = info["duration"]
                pos = info["position"]
                if dur > 0:
                    self.scale_progress.set_range(0, dur)
                    if not self.seeking:
                        self.scale_progress.set_value(pos)
                    self.lbl_total_time.set_text(format_seconds(dur))
                    self.lbl_cur_time.set_text(format_seconds(pos))
                else:
                    self.scale_progress.set_range(0, max(1, pos))
                    if not self.seeking:
                        self.scale_progress.set_value(pos)
                    self.lbl_total_time.set_text("--:--")
                    self.lbl_cur_time.set_text(format_seconds(pos))

                vol = info["volume"]
                self.scale_vol.set_value(vol)
                if vol == 0:
                    self.btn_vol_icon.set_label(ICONS["vol_mute"])
                elif vol < 50:
                    self.btn_vol_icon.set_label(ICONS["vol_low"])
                else:
                    self.btn_vol_icon.set_label(ICONS["vol_high"])

                art_url = info.get("art_url", "")
                if art_url != self.current_art_url:
                    self.current_art_url = art_url
                    self.load_cover_art_async(art_url)

            finally:
                self.updating_ui = False

        def load_cover_art_async(self, art_url: str):
            if not art_url:
                self.cover_stack.set_visible_child_name("placeholder")
                return

            def worker():
                local_path = None
                try:
                    if art_url.startswith("file://"):
                        local_path = urllib.parse.unquote(
                            urllib.parse.urlparse(art_url).path
                        )
                    elif art_url.startswith("http://") or art_url.startswith("https://"):
                        h = hashlib.md5(art_url.encode("utf-8")).hexdigest()
                        cached = os.path.join(ART_CACHE_DIR, f"{h}.jpg")
                        if not os.path.exists(cached):
                            urllib.request.urlretrieve(art_url, cached)
                        local_path = cached
                    elif os.path.exists(art_url):
                        local_path = art_url

                    if local_path and os.path.exists(local_path):
                        from gi.repository import GdkPixbuf

                        pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                            local_path, 64, 64, True
                        )
                        GLib.idle_add(self._apply_cover_pixbuf, pb)
                    else:
                        GLib.idle_add(self.cover_stack.set_visible_child_name, "placeholder")
                except Exception:
                    GLib.idle_add(self.cover_stack.set_visible_child_name, "placeholder")

            threading.Thread(target=worker, daemon=True).start()

        def _apply_cover_pixbuf(self, pixbuf):
            self.img_cover.set_from_pixbuf(pixbuf)
            self.cover_stack.set_visible_child_name("image")

        def on_timer_tick(self):
            if self.is_visible:
                self.refresh_state()
            return True

        def check_theme(self):
            m = palette_mtime()
            if m != self._theme_mtime:
                self._theme_mtime = m
                try:
                    style_provider.load_from_data(build_css().encode("utf-8"))
                except Exception:
                    pass
            return True

        def update_position(self, target_x=None):
            if target_x is None:
                cx, _ = get_cursor_pos()
                target_x = cx
            if target_x is not None:
                card_width = 280
                screen_w = 1366
                try:
                    screen = Gdk.Screen.get_default()
                    if screen:
                        screen_w = screen.get_width()
                except Exception:
                    pass
                margin_left = int(target_x - card_width / 2)
                margin_left = max(10, min(screen_w - card_width - 10, margin_left))
                GtkLayerShell.set_margin(self.win, GtkLayerShell.Edge.LEFT, margin_left)

        def show(self, target_x=None):
            self.update_position(target_x)
            self.refresh_state()
            self.bg_win.show_all()
            self.win.show_all()
            self.is_visible = True

        def hide(self):
            self.win.hide()
            self.bg_win.hide()
            self.is_visible = False

        def toggle(self, target_x=None):
            if self.is_visible:
                self.hide()
            else:
                self.show(target_x)

        def on_play_pause_clicked(self, btn):
            subprocess.run(["playerctl", "play-pause"], capture_output=True)
            self.signal_waybar()
            GLib.timeout_add(100, self.refresh_state)

        def on_prev_clicked(self, btn):
            subprocess.run(["playerctl", "previous"], capture_output=True)
            self.signal_waybar()
            GLib.timeout_add(150, self.refresh_state)

        def on_next_clicked(self, btn):
            subprocess.run(["playerctl", "next"], capture_output=True)
            self.signal_waybar()
            GLib.timeout_add(150, self.refresh_state)

        def on_progress_change_value(self, scale, scroll, value):
            self.seeking = True
            pos = float(value)
            self.lbl_cur_time.set_text(format_seconds(pos))

            def do_seek():
                subprocess.run(
                    ["playerctl", "position", str(int(pos))], capture_output=True
                )
                self.seeking = False
                return False

            GLib.timeout_add(150, do_seek)
            return False

        def on_vol_icon_clicked(self, btn):
            curr = self.current_info.get("volume", 100)
            target = 0 if curr > 0 else 100
            val_frac = round(target / 100.0, 2)
            subprocess.run(["playerctl", "volume", str(val_frac)], capture_output=True)
            self.refresh_state()
            self.signal_waybar()

        def on_volume_changed(self, scale):
            if self.updating_ui:
                return
            val = int(scale.get_value())
            if val == 0:
                self.btn_vol_icon.set_label(ICONS["vol_mute"])
            elif val < 50:
                self.btn_vol_icon.set_label(ICONS["vol_low"])
            else:
                self.btn_vol_icon.set_label(ICONS["vol_high"])

            if self.vol_timer_id:
                GLib.source_remove(self.vol_timer_id)

            def do_vol():
                val_frac = round(val / 100.0, 2)
                subprocess.run(["playerctl", "volume", str(val_frac)], capture_output=True)
                self.signal_waybar()
                self.vol_timer_id = None
                return False

            self.vol_timer_id = GLib.timeout_add(40, do_vol)

        def signal_waybar(self):
            subprocess.run(["pkill", "-RTMIN+7", "waybar"], capture_output=True)

    app = MusicPlayerPopup()
    if start_visible:
        app.show(initial_pos)

    def socket_listener():
        if os.path.exists(SOCK_PATH):
            try:
                os.unlink(SOCK_PATH)
            except Exception:
                pass
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(SOCK_PATH)
        srv.listen(5)
        while True:
            try:
                conn, _ = srv.accept()
                raw = conn.recv(128).decode("utf-8").strip()
                parts = raw.split()
                cmd = parts[0].lower() if parts else ""
                pos_x = int(parts[1]) if len(parts) > 1 and parts[1].lstrip("-").isdigit() else None
                if cmd == "toggle":
                    GLib.idle_add(app.toggle, pos_x)
                    conn.sendall(b"ok\n")
                elif cmd == "show":
                    GLib.idle_add(app.show, pos_x)
                    conn.sendall(b"ok\n")
                elif cmd == "hide":
                    GLib.idle_add(app.hide)
                    conn.sendall(b"ok\n")
                elif cmd == "status":
                    res = get_waybar_status_json() + "\n"
                    conn.sendall(res.encode("utf-8"))
                else:
                    conn.sendall(b"unknown\n")
                conn.close()
            except Exception:
                break

    threading.Thread(target=socket_listener, daemon=True).start()
    Gtk.main()

def client_send(cmd: str):
    if not os.path.exists(SOCK_PATH):
        return False, ""
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1.0)
        s.connect(SOCK_PATH)
        s.sendall(f"{cmd}\n".encode("utf-8"))
        resp = s.recv(1024).decode("utf-8").strip()
        s.close()
        return True, resp
    except Exception:
        return False, ""

def main():
    if len(sys.argv) < 2:
        print("Usage: music_player.py [toggle|show|hide|status|daemon]")
        return

    arg = sys.argv[1].lower()

    if arg == "status":
        ok, resp = client_send("status")
        if ok and resp:
            print(resp)
        else:
            print(get_waybar_status_json())
        return

    if arg in ("toggle", "show", "hide"):
        cx, _ = get_cursor_pos()
        cmd = f"{arg} {cx}" if cx is not None else arg
        ok, _ = client_send(cmd)
        if not ok:
            script_path = os.path.abspath(__file__)
            extra = ["--pos", str(cx)] if cx is not None else []
            subprocess.Popen(["/usr/bin/python3", script_path, "daemon", "--show"] + extra)
        return

    if arg == "daemon":
        start_vis = "--show" in sys.argv
        pos_idx = sys.argv.index("--pos") if "--pos" in sys.argv else -1
        init_pos = int(sys.argv[pos_idx + 1]) if pos_idx != -1 and pos_idx + 1 < len(sys.argv) and sys.argv[pos_idx + 1].lstrip("-").isdigit() else None
        run_gui_daemon(start_visible=start_vis, initial_pos=init_pos)

if __name__ == "__main__":
    main()
