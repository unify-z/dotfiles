#!/usr/bin/env python3
import os
import re
import sys
import glob
import json
import time
import socket
import subprocess
import threading
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import md3_tokens
import bt_backend

CC_CSS_PATH = os.path.join(BASE_DIR, "ui", "cc_md3.css")

def build_css():
    try:
        with open(CC_CSS_PATH, "r", encoding="utf-8") as f:
            components = f.read()
    except OSError:
        components = ""
    return md3_tokens.css_variables() + "\n" + components

def palette_mtime():
    return md3_tokens.theme_mtime()

UID = os.getuid()
RUNDIR = f"/run/user/{UID}"
SOCK_PATH = os.path.join(RUNDIR, "hypr_control_center.sock")
STATE_DIR = os.path.expanduser("~/.local/state/hypr")
SHADER_DIR = os.path.expanduser("~/.config/hypr/shaders")

os.makedirs(STATE_DIR, exist_ok=True)
os.makedirs(SHADER_DIR, exist_ok=True)

DND_FILE = os.path.join(STATE_DIR, "dnd.state")
NIGHT_FILE = os.path.join(STATE_DIR, "nightlight.state")
BRIGHT_FILE = os.path.join(STATE_DIR, "brightness.state")
SHADER_FILE = os.path.join(SHADER_DIR, "screen_filter.frag")

ICONS = {
    "wifi_full": "󰤨",
    "wifi_off": "󰤮",
    "ethernet": "󰈀",
    "network_off": "󰤮",
    "volume_high": "󰕾",
    "volume_med": "󰖀",
    "volume_low": "󰕿",
    "volume_mute": "󰝟",
    "brightness_high": "󰃠",
    "brightness_med": "󰃟",
    "brightness_low": "󰃞",
    "bluetooth_on": "󰂯",
    "bluetooth_off": "󰂲",
    "bt_back": "󰁍",
    "bt_search": "󰍉",
    "bt_device": "󰂯",
    "dnd_on": "󰍶",
    "dnd_off": "󰍶",
    "night_on": "󰖔",
    "night_off": "󰖔",
    "clipboard": "󰅍",
    "screenshot": "󰹑",
    "terminal": "",
    "files": "",
    "browser": "",
    "settings": "󰒓",
    "float": "󰖲",
    "stash": "󱂬",
    "lock": "󰌾",
    "suspend": "󰤄",
    "reboot": "󰑓",
    "power": "󰐥",
    "close": "󰅖",
}

def get_volume_info():
    try:
        out = subprocess.check_output(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"], text=True, stderr=subprocess.DEVNULL)
        parts = out.strip().split()
        val = int(round(float(parts[1]) * 100)) if len(parts) > 1 else 100
        muted = "[MUTED]" in out
        return val, muted
    except Exception:
        return 100, False

def set_volume_percent(val):
    val = max(0, min(150, int(val)))
    frac = round(val / 100.0, 2)
    try:
        subprocess.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", str(frac)], capture_output=True)
    except Exception:
        pass

def toggle_volume_mute():
    try:
        subprocess.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"], capture_output=True)
    except Exception:
        pass

def get_network_info():
    try:
        out = subprocess.check_output(["nmcli", "-t", "-f", "active,ssid,bars,device", "dev", "wifi"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if line.startswith("yes:"):
                parts = line.split(":")
                ssid = parts[1] if len(parts) > 1 else "Wi-Fi"
                return ICONS["wifi_full"], "Wi-Fi", ssid, True
    except Exception:
        pass

    try:
        out = subprocess.check_output(["nmcli", "-t", "-f", "TYPE,STATE,CONNECTION", "dev", "status"], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            parts = line.split(":")
            if len(parts) >= 3 and parts[0] == "ethernet" and "connected" in parts[1]:
                conn_name = parts[2] if parts[2] else "以太网"
                return ICONS["ethernet"], "以太网", conn_name, True
    except Exception:
        pass

    try:
        out = subprocess.check_output(["nmcli", "radio", "wifi"], text=True, stderr=subprocess.DEVNULL).strip()
        if out == "enabled":
            return ICONS["wifi_off"], "Wi-Fi", "未连接", False
    except Exception:
        pass

    return ICONS["network_off"], "网络", "未连接", False

def toggle_wifi():
    try:
        out = subprocess.check_output(["nmcli", "radio", "wifi"], text=True, stderr=subprocess.DEVNULL).strip()
        new_state = "off" if out == "enabled" else "on"
        subprocess.run(["nmcli", "radio", "wifi", new_state], capture_output=True)
    except Exception:
        pass

def get_brightness_percent():
    devs = glob.glob("/sys/class/backlight/*")
    if devs:
        try:
            with open(os.path.join(devs[0], "max_brightness")) as f:
                max_b = int(f.read().strip())
            with open(os.path.join(devs[0], "brightness")) as f:
                curr_b = int(f.read().strip())
            return int(round((curr_b / max_b) * 100))
        except Exception:
            pass

    if os.path.exists(BRIGHT_FILE):
        try:
            with open(BRIGHT_FILE) as f:
                return max(10, min(100, int(f.read().strip())))
        except Exception:
            pass
    return 100

def get_night_light_state():
    if os.path.exists(NIGHT_FILE):
        try:
            with open(NIGHT_FILE) as f:
                return f.read().strip() == "1"
        except Exception:
            pass
    return False

def apply_screen_shader(brightness_pct, night_light):
    brightness_pct = max(10, min(100, int(brightness_pct)))

    try:
        with open(BRIGHT_FILE, "w") as f:
            f.write(str(brightness_pct))
        with open(NIGHT_FILE, "w") as f:
            f.write("1" if night_light else "0")
    except Exception:
        pass

    devs = glob.glob("/sys/class/backlight/*")
    if devs:
        try:
            with open(os.path.join(devs[0], "max_brightness")) as f:
                max_b = int(f.read().strip())
            curr_b = int(round((brightness_pct / 100.0) * max_b))
            with open(os.path.join(devs[0], "brightness"), "w") as f:
                f.write(str(curr_b))
        except Exception:
            pass

    try:
        subprocess.run(["hyprctl", "repl", 'return hl.config({ decoration = { screen_shader = "" } })'], capture_output=True)
    except Exception:
        pass

def get_dnd_state():
    if os.path.exists(DND_FILE):
        try:
            with open(DND_FILE) as f:
                return f.read().strip() == "1"
        except Exception:
            pass
    return False

def set_dnd_state(val):
    with open(DND_FILE, "w") as f:
        f.write("1" if val else "0")
    try:
        subprocess.run(["makoctl", "mode", "-a" if val else "-r", "dnd"], capture_output=True)
    except Exception:
        pass

def signal_waybar():
    subprocess.run(["pkill", "-RTMIN+9", "waybar"], capture_output=True)

def get_bluetooth_state():
    """Lightweight Bluetooth summary for the tile / waybar status."""
    snap = bt_backend.sync_snapshot()
    if snap.get("ok") and snap.get("adapter"):
        powered, names, adapter_name, discovering = bt_backend.summarize(snap)
        return {
            "ok": True,
            "powered": powered,
            "connected": names,
            "name": adapter_name,
            "discovering": discovering,
        }
    return {"ok": False, "powered": False, "connected": [], "name": "", "discovering": False}


def is_bluetooth_active():
    st = get_bluetooth_state()
    if st["ok"]:
        return st["powered"]
    try:
        rf = subprocess.check_output(["rfkill", "list", "bluetooth"], text=True, stderr=subprocess.DEVNULL)
        if not rf.strip():
            return False
        return "blocked: no" in rf and "Soft blocked: no" in rf and "Hard blocked: no" in rf
    except Exception:
        return False


def get_status_json():
    vol, muted = get_volume_info()
    bright = get_brightness_percent()
    net_icon, net_title, net_sub, net_conn = get_network_info()
    bt_state = get_bluetooth_state()
    bt_active = is_bluetooth_active()
    dnd = get_dnd_state()
    nl = get_night_light_state()

    icons = [net_icon]
    if bt_active:
        icons.append(ICONS["bluetooth_on"])
    if dnd:
        icons.append(ICONS["dnd_on"])
    if nl:
        icons.append(ICONS["night_on"])
    icons.append(ICONS["settings"])

    text = " ".join(icons)

    if not bt_state["ok"]:
        bt_text = "不可用"
    elif not bt_state["powered"]:
        bt_text = "未开启"
    elif bt_state["connected"]:
        bt_text = "已连接 " + "、".join(bt_state["connected"])
    else:
        bt_text = "开启（未连接）"

    tooltip_lines = [
        "󰒓 控制中心 (点击打开，或按 Super+A)",
        f"• 网络: {net_title} ({net_sub})",
        f"• 蓝牙: {bt_text}",
        f"• 勿扰模式: {'开启 (通知静音)' if dnd else '关闭'}",
        f"• 护眼夜间: {'开启' if nl else '关闭'}",
        f"• 屏幕亮度: {bright}%",
        f"• 系统音量: {vol}%{' [静音]' if muted else ''}",
    ]

    return json.dumps({
        "text": text,
        "alt": "quicksettings",
        "tooltip": "\n".join(tooltip_lines),
        "class": "quicksettings"
    }, ensure_ascii=False)

def run_gui_daemon(start_visible=False):
    import gi
    gi.require_version('Gtk', '3.0')
    gi.require_version('Gdk', '3.0')
    gi.require_version('GtkLayerShell', '0.1')
    from gi.repository import Gtk, Gdk, GtkLayerShell, GLib
    try:
        import dbus.mainloop.glib
        dbus.mainloop.glib.DBusGMainLoop(set_as_default=True)
    except Exception:
        pass

    css_data = build_css().encode("utf-8")

    style_provider = Gtk.CssProvider()
    style_provider.load_from_data(css_data)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(),
        style_provider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
    )

    class ControlCenterApp:
        def __init__(self):
            self.is_visible = False
            self.updating_ui = False
            self._theme_mtime = palette_mtime()
            self.bright_timer_id = None
            self.vol_timer_id = None
            self.bt = bt_backend.BluetoothBackend(gui=True)
            self.bt_view_sig = None
            self.bt_busy = set()
            self.bt_scan_deadline = 0.0
            self.bt_msg_timer = None
            self.bt_last_snapshot = None
            self.bt_power_busy = False
            self.bt_remove_arm = None
            self.bt_remove_timer = None

            self.bg_win = Gtk.Window(name="cc-bg")
            GtkLayerShell.init_for_window(self.bg_win)
            GtkLayerShell.set_layer(self.bg_win, GtkLayerShell.Layer.TOP)
            for edge in [GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM, GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT]:
                GtkLayerShell.set_anchor(self.bg_win, edge, True)
            self.bg_win.connect("button-press-event", lambda w, e: self.hide())

            self.win = Gtk.Window(name="cc-window")
            GtkLayerShell.init_for_window(self.win)
            GtkLayerShell.set_layer(self.win, GtkLayerShell.Layer.TOP)
            GtkLayerShell.set_namespace(self.win, "control-center")
            GtkLayerShell.set_anchor(self.win, GtkLayerShell.Edge.TOP, True)
            GtkLayerShell.set_anchor(self.win, GtkLayerShell.Edge.RIGHT, True)
            GtkLayerShell.set_margin(self.win, GtkLayerShell.Edge.TOP, 32)
            GtkLayerShell.set_margin(self.win, GtkLayerShell.Edge.RIGHT, 12)
            GtkLayerShell.set_keyboard_mode(self.win, GtkLayerShell.KeyboardMode.ON_DEMAND)

            self.win.connect("key-press-event", self.on_key_press)

            container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            container.get_style_context().add_class("cc-container")
            container.set_size_request(344, -1)

            self.stack = Gtk.Stack()
            self.stack.set_transition_type(Gtk.StackTransitionType.SLIDE_LEFT_RIGHT)
            self.stack.set_transition_duration(180)
            self.stack.set_hhomogeneous(True)
            self.stack.set_vhomogeneous(False)

            main_page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
            self.main_page = main_page

            header_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)

            dt = datetime.datetime.now()
            weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            date_str = f"{weekdays[dt.weekday()]} {dt.month}月{dt.day}日"

            title_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            self.lbl_time = Gtk.Label(label=dt.strftime("%H:%M"), xalign=0)
            self.lbl_time.get_style_context().add_class("cc-time-label")
            self.lbl_date = Gtk.Label(label=date_str, xalign=0)
            self.lbl_date.get_style_context().add_class("cc-date-label")
            title_vbox.pack_start(self.lbl_time, False, False, 0)
            title_vbox.pack_start(self.lbl_date, False, False, 0)
            header_box.pack_start(title_vbox, True, True, 0)

            btn_settings = Gtk.Button(label=ICONS["settings"])
            btn_settings.set_tooltip_text("网络连接设置")
            btn_settings.get_style_context().add_class("cc-icon-btn")
            btn_settings.connect("clicked", self.on_open_settings)
            header_box.pack_end(btn_settings, False, False, 0)

            btn_close = Gtk.Button(label=ICONS["close"])
            btn_close.set_tooltip_text("关闭控制中心 (Esc)")
            btn_close.get_style_context().add_class("cc-icon-btn")
            btn_close.connect("clicked", lambda b: self.hide())
            header_box.pack_end(btn_close, False, False, 0)

            main_page.pack_start(header_box, False, False, 0)

            grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
            grid.set_margin_top(4)

            self.btn_net, self.icon_net, self.title_net, self.sub_net = self.create_tile(
                ICONS["wifi_full"], "网络", "未连接", self.on_tile_wifi
            )
            grid.attach(self.btn_net, 0, 0, 1, 1)

            self.btn_bt, self.icon_bt, self.title_bt, self.sub_bt = self.create_tile(
                ICONS["bluetooth_off"], "蓝牙", "未开启", self.on_tile_bt
            )
            grid.attach(self.btn_bt, 1, 0, 1, 1)

            self.btn_dnd, self.icon_dnd, self.title_dnd, self.sub_dnd = self.create_tile(
                ICONS["dnd_off"], "勿扰模式", "接收通知", self.on_tile_dnd
            )
            grid.attach(self.btn_dnd, 0, 1, 1, 1)

            self.btn_nl, self.icon_nl, self.title_nl, self.sub_nl = self.create_tile(
                ICONS["night_off"], "护眼夜间", "正常色温", self.on_tile_nightlight
            )
            grid.attach(self.btn_nl, 1, 1, 1, 1)

            self.btn_clip, self.icon_clip, self.title_clip, self.sub_clip = self.create_tile(
                ICONS["clipboard"], "剪贴板", "历史记录", self.on_tile_clipboard
            )
            grid.attach(self.btn_clip, 0, 2, 1, 1)

            self.btn_shot, self.icon_shot, self.title_shot, self.sub_shot = self.create_tile(
                ICONS["screenshot"], "屏幕截图", "截取选区", self.on_tile_screenshot
            )
            grid.attach(self.btn_shot, 1, 2, 1, 1)

            main_page.pack_start(grid, False, False, 0)

            vol_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            vol_box.get_style_context().add_class("cc-slider-box")

            self.btn_vol_icon = Gtk.Button(label=ICONS["volume_high"])
            self.btn_vol_icon.set_tooltip_text("点击静音/恢复")
            self.btn_vol_icon.get_style_context().add_class("cc-slider-icon-btn")
            self.btn_vol_icon.get_style_context().add_class("cc-slider-icon-vol")
            self.btn_vol_icon.connect("clicked", self.on_vol_icon_clicked)
            vol_box.pack_start(self.btn_vol_icon, False, False, 0)

            self.scale_vol = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
            self.scale_vol.set_draw_value(False)
            self.scale_vol.get_style_context().add_class("vol-scale")
            self.scale_vol.connect("value-changed", self.on_vol_scale_changed)
            vol_box.pack_start(self.scale_vol, True, True, 0)

            self.lbl_vol_val = Gtk.Label(label="100%")
            self.lbl_vol_val.get_style_context().add_class("cc-val-label")
            vol_box.pack_end(self.lbl_vol_val, False, False, 0)

            main_page.pack_start(vol_box, False, False, 0)

            bright_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            bright_box.get_style_context().add_class("cc-slider-box")

            self.btn_bright_icon = Gtk.Button(label=ICONS["brightness_high"])
            self.btn_bright_icon.set_tooltip_text("点击切换 100% / 50%")
            self.btn_bright_icon.get_style_context().add_class("cc-slider-icon-btn")
            self.btn_bright_icon.get_style_context().add_class("cc-slider-icon-bright")
            self.btn_bright_icon.connect("clicked", self.on_bright_icon_clicked)
            bright_box.pack_start(self.btn_bright_icon, False, False, 0)

            self.scale_bright = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 10, 100, 1)
            self.scale_bright.set_draw_value(False)
            self.scale_bright.get_style_context().add_class("bright-scale")
            self.scale_bright.connect("value-changed", self.on_bright_scale_changed)
            bright_box.pack_start(self.scale_bright, True, True, 0)

            self.lbl_bright_val = Gtk.Label(label="100%")
            self.lbl_bright_val.get_style_context().add_class("cc-val-label")
            bright_box.pack_end(self.lbl_bright_val, False, False, 0)

            main_page.pack_start(bright_box, False, False, 0)

            apps_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            apps_box.set_homogeneous(True)

            btn_term = Gtk.Button(label=f"{ICONS['terminal']} 终端")
            btn_term.get_style_context().add_class("cc-app-btn")
            btn_term.connect("clicked", lambda b: self.launch_app("ghostty"))
            apps_box.pack_start(btn_term, True, True, 0)

            btn_files = Gtk.Button(label=f"{ICONS['files']} 文件")
            btn_files.get_style_context().add_class("cc-app-btn")
            btn_files.connect("clicked", lambda b: self.launch_app("thunar"))
            apps_box.pack_start(btn_files, True, True, 0)

            btn_float = Gtk.Button(label=f"{ICONS['float']} 浮动")
            btn_float.get_style_context().add_class("cc-app-btn")
            btn_float.connect("clicked", self.on_toggle_float)
            apps_box.pack_start(btn_float, True, True, 0)

            btn_stash = Gtk.Button(label=f"{ICONS['stash']} 收纳")
            btn_stash.get_style_context().add_class("cc-app-btn")
            btn_stash.connect("clicked", self.on_toggle_stash)
            apps_box.pack_start(btn_stash, True, True, 0)

            main_page.pack_start(apps_box, False, False, 0)

            footer = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            footer.get_style_context().add_class("cc-footer")

            btn_lock = Gtk.Button(label=ICONS["lock"])
            btn_lock.set_tooltip_text("锁定屏幕 (Super+L)")
            btn_lock.get_style_context().add_class("cc-pbtn")
            btn_lock.get_style_context().add_class("lock")
            btn_lock.connect("clicked", lambda b: self.exec_action("swaylock"))
            footer.pack_start(btn_lock, True, True, 0)

            btn_suspend = Gtk.Button(label=ICONS["suspend"])
            btn_suspend.set_tooltip_text("系统睡眠")
            btn_suspend.get_style_context().add_class("cc-pbtn")
            btn_suspend.get_style_context().add_class("suspend")
            btn_suspend.connect("clicked", lambda b: self.exec_action("systemctl suspend"))
            footer.pack_start(btn_suspend, True, True, 0)

            btn_reboot = Gtk.Button(label=ICONS["reboot"])
            btn_reboot.set_tooltip_text("重启电脑")
            btn_reboot.get_style_context().add_class("cc-pbtn")
            btn_reboot.get_style_context().add_class("reboot")
            btn_reboot.connect("clicked", lambda b: self.exec_action("systemctl reboot"))
            footer.pack_start(btn_reboot, True, True, 0)

            btn_power = Gtk.Button(label=ICONS["power"])
            btn_power.set_tooltip_text("关闭电脑")
            btn_power.get_style_context().add_class("cc-pbtn")
            btn_power.get_style_context().add_class("power")
            btn_power.connect("clicked", lambda b: self.exec_action("systemctl poweroff"))
            footer.pack_start(btn_power, True, True, 0)

            main_page.pack_start(footer, False, False, 0)

            self.bt_page = self.build_bt_page()
            self.stack.add_named(self.main_page, "main")
            self.stack.add_named(self.bt_page, "bt")
            container.pack_start(self.stack, True, True, 0)

            self.win.add(container)

            self.refresh_state()

            GLib.timeout_add_seconds(2, self.on_timer_tick)
            GLib.timeout_add_seconds(1, self.on_bt_tick)
            GLib.timeout_add_seconds(3, self.check_theme)

            if start_visible:
                if start_visible == "bt":
                    self.show_bt_page()
                else:
                    self.show()

        def create_tile(self, icon_str, title_str, sub_str, callback):
            btn = Gtk.Button()
            btn.get_style_context().add_class("cc-tile")

            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            box.set_valign(Gtk.Align.CENTER)

            icon = Gtk.Label(label=icon_str)
            icon.get_style_context().add_class("cc-tile-icon")
            icon.set_valign(Gtk.Align.CENTER)
            icon.set_yalign(0.5)
            box.pack_start(icon, False, False, 0)

            text_vbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            text_vbox.set_valign(Gtk.Align.CENTER)
            title = Gtk.Label(label=title_str, xalign=0)
            title.get_style_context().add_class("cc-tile-title")
            title.set_valign(Gtk.Align.CENTER)
            sub = Gtk.Label(label=sub_str, xalign=0)
            sub.get_style_context().add_class("cc-tile-sub")
            sub.set_valign(Gtk.Align.CENTER)
            text_vbox.pack_start(title, False, False, 0)
            text_vbox.pack_start(sub, False, False, 0)
            box.pack_start(text_vbox, True, True, 0)

            btn.add(box)
            btn.connect("clicked", callback)
            return btn, icon, title, sub

        # ------------------------------------------------------------ Bluetooth page
        def build_bt_page(self):
            page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

            header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            btn_back = Gtk.Button(label=ICONS["bt_back"])
            btn_back.set_tooltip_text("返回 (Esc)")
            btn_back.get_style_context().add_class("cc-icon-btn")
            btn_back.connect("clicked", lambda b: self.show_main_page())
            header.pack_start(btn_back, False, False, 0)

            title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            title_box.set_valign(Gtk.Align.CENTER)
            lbl_title = Gtk.Label(label="蓝牙", xalign=0)
            lbl_title.get_style_context().add_class("cc-page-title")
            self.lbl_bt_header_sub = Gtk.Label(label="正在读取适配器状态…", xalign=0)
            self.lbl_bt_header_sub.get_style_context().add_class("cc-page-sub")
            title_box.pack_start(lbl_title, False, False, 0)
            title_box.pack_start(self.lbl_bt_header_sub, False, False, 0)
            header.pack_start(title_box, True, True, 0)

            btn_close = Gtk.Button(label=ICONS["close"])
            btn_close.set_tooltip_text("关闭控制中心 (Esc)")
            btn_close.get_style_context().add_class("cc-icon-btn")
            btn_close.connect("clicked", lambda b: self.hide())
            header.pack_end(btn_close, False, False, 0)
            page.pack_start(header, False, False, 0)

            body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)

            self.btn_bt_power, self.ic_bt_power, self.t_bt_power, self.s_bt_power = self.create_tile(
                ICONS["bluetooth_off"], "蓝牙已关闭", "点击开启蓝牙", self.on_bt_power_clicked
            )
            body.pack_start(self.btn_bt_power, False, False, 0)

            self.btn_bt_scan, self.ic_bt_scan, self.t_bt_scan, self.s_bt_scan = self.create_tile(
                ICONS["bt_search"], "搜索附近设备", "发现可连接的蓝牙设备", self.on_bt_scan_clicked
            )
            body.pack_start(self.btn_bt_scan, False, False, 0)

            self.lbl_bt_msg = Gtk.Label(label="", xalign=0)
            self.lbl_bt_msg.get_style_context().add_class("bt-msg")
            self.lbl_bt_msg.set_line_wrap(True)
            self.lbl_bt_msg.set_no_show_all(True)
            self.lbl_bt_msg.hide()
            body.pack_start(self.lbl_bt_msg, False, False, 0)

            head_p = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            head_p.get_style_context().add_class("bt-section-head")
            lbl_p = Gtk.Label(label="已配对设备", xalign=0)
            lbl_p.get_style_context().add_class("bt-section-title")
            self.lbl_bt_paired_count = Gtk.Label(label="0", xalign=1)
            self.lbl_bt_paired_count.get_style_context().add_class("bt-section-count")
            head_p.pack_start(lbl_p, True, True, 0)
            head_p.pack_end(self.lbl_bt_paired_count, False, False, 0)
            body.pack_start(head_p, False, False, 0)

            self.box_bt_paired = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            body.pack_start(self.box_bt_paired, False, False, 0)

            head_n = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            head_n.get_style_context().add_class("bt-section-head")
            lbl_n = Gtk.Label(label="附近设备", xalign=0)
            lbl_n.get_style_context().add_class("bt-section-title")
            self.lbl_bt_nearby_count = Gtk.Label(label="0", xalign=1)
            self.lbl_bt_nearby_count.get_style_context().add_class("bt-section-count")
            head_n.pack_start(lbl_n, True, True, 0)
            head_n.pack_end(self.lbl_bt_nearby_count, False, False, 0)
            body.pack_start(head_n, False, False, 0)

            self.box_bt_nearby = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            body.pack_start(self.box_bt_nearby, False, False, 0)

            page.pack_start(body, False, False, 0)
            return page

        @staticmethod
        def _truncate(text, limit=18):
            s = re.sub(r"\s+", " ", str(text or "").strip())
            return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"

        @staticmethod
        def _is_hex_alias(name, address=""):
            s = (name or "").strip()
            if not s:
                return True
            return bool(re.fullmatch(r"([0-9A-Fa-f]{2}[-:]){5}[0-9A-Fa-f]{2}", s))

        def _device_icon(self, d):
            ic = (d.get("icon") or "").strip()
            if ic in bt_backend.DEVICE_ICONS:
                return bt_backend.DEVICE_ICONS[ic]
            uuids = d.get("uuids") or []
            if any(u in ("110b", "110a", "110e", "111e", "1108") for u in uuids):
                return bt_backend.DEVICE_ICONS["audio-headset"]
            return ICONS["bt_device"]

        def _show_bt_msg(self, text, error=False):
            if self.bt_msg_timer:
                GLib.source_remove(self.bt_msg_timer)
                self.bt_msg_timer = None
            if not text:
                self.lbl_bt_msg.hide()
                return
            self.lbl_bt_msg.set_text(text)
            ctx = self.lbl_bt_msg.get_style_context()
            if error:
                ctx.add_class("error")
            else:
                ctx.remove_class("error")
            self.lbl_bt_msg.show()

            def clear():
                self.lbl_bt_msg.hide()
                self.bt_msg_timer = None
                return False

            self.bt_msg_timer = GLib.timeout_add_seconds(5, clear)

        def _prepare_bt_lists(self, snap):
            devices = snap.get("devices", []) if snap else []
            paired_raw = []
            paired_names = set()
            for d in devices:
                if not (d.get("paired") or d.get("bonded")):
                    continue
                nm = d.get("name") or ""
                if self._is_hex_alias(nm, d.get("address", "")) and not d.get("connected"):
                    if not d.get("class") and not d.get("icon"):
                        continue
                paired_raw.append(d)
                if nm.strip():
                    paired_names.add(nm.strip().lower())
            # dedupe paired by name, prefer connected/public/classic
            pbest = {}
            for d in paired_raw:
                key = (d.get("name") or d.get("address") or "").strip().lower()
                score = (
                    1 if d.get("connected") else 0,
                    1 if d.get("address_type") == "public" else 0,
                    1 if d.get("class") is not None else 0,
                )
                if key not in pbest or score > pbest[key][0]:
                    pbest[key] = (score, d)
            paired = [v[1] for v in pbest.values()]
            paired.sort(key=lambda d: (not d.get("connected"), (d.get("name") or "").lower()))

            paired_addr_by_name = {
                (d.get("name") or "").strip().lower(): d.get("address")
                for d in paired
            }
            nearby_best = {}
            for d in devices:
                if d.get("paired") or d.get("bonded"):
                    continue
                nm = (d.get("name") or "").strip()
                if self._is_hex_alias(nm, d.get("address", "")):
                    continue
                key = nm.lower()
                if key in paired_names and d.get("address") != paired_addr_by_name.get(key):
                    # likely the LE advertising twin of a paired classic device
                    if d.get("address_type") == "random" or d.get("class") is None:
                        continue
                score = (
                    1 if d.get("address_type") == "public" else 0,
                    1 if d.get("class") is not None else 0,
                    1 if d.get("icon") in bt_backend.DEVICE_ICONS else 0,
                    d.get("rssi") if d.get("rssi") is not None else -999,
                )
                if key not in nearby_best or score > nearby_best[key][0]:
                    nearby_best[key] = (score, d)
            nearby = [v[1] for v in nearby_best.values()]
            nearby.sort(key=lambda d: (
                -(d.get("rssi") if d.get("rssi") is not None else -999),
                (d.get("name") or "").lower(),
            ))
            return paired, nearby

        def _device_subtitle(self, d, paired):
            if paired:
                if d.get("connected"):
                    s = "已连接"
                    if d.get("battery") is not None:
                        s += f" · 电量 {d['battery']}%"
                    return s
                return "已配对 · 未连接"
            if d.get("rssi") is not None:
                return f"可配对 · 信号 {d['rssi']} dBm"
            return "可配对"

        def _make_empty_label(self, text):
            lbl = Gtk.Label(label=text, xalign=0.5)
            lbl.get_style_context().add_class("bt-empty")
            lbl.set_line_wrap(True)
            lbl.set_justify(Gtk.Justification.CENTER)
            return lbl

        def _make_bt_row(self, d, paired):
            path = d["path"]
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.get_style_context().add_class("bt-device-row")
            if d.get("connected"):
                row.get_style_context().add_class("connected")

            icon = Gtk.Label(label=self._device_icon(d))
            icon.get_style_context().add_class("bt-device-icon")
            icon.set_valign(Gtk.Align.CENTER)
            row.pack_start(icon, False, False, 0)

            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
            info.set_valign(Gtk.Align.CENTER)
            name = Gtk.Label(label=self._truncate(d.get("name") or d.get("address") or "未命名设备", 16), xalign=0)
            name.get_style_context().add_class("bt-device-name")
            sub = Gtk.Label(label=self._device_subtitle(d, paired), xalign=0)
            sub.get_style_context().add_class("bt-device-sub")
            info.pack_start(name, False, False, 0)
            info.pack_start(sub, False, False, 0)
            row.pack_start(info, True, True, 0)

            busy = path in self.bt_busy
            if paired:
                if d.get("connected"):
                    btn = Gtk.Button(label="断开")
                    btn.get_style_context().add_class("bt-pill")
                    btn.get_style_context().add_class("connected")
                    btn.set_tooltip_text("断开连接")
                    btn.connect("clicked", lambda b, dd=d: self.on_bt_disconnect(dd))
                else:
                    btn = Gtk.Button(label="连接中…" if busy else "连接")
                    btn.get_style_context().add_class("bt-pill")
                    btn.get_style_context().add_class("primary")
                    btn.set_tooltip_text("连接设备")
                    btn.connect("clicked", lambda b, dd=d: self.on_bt_connect(dd))
                btn.set_valign(Gtk.Align.CENTER)
                btn.set_sensitive(not busy)
                row.pack_end(btn, False, False, 0)

                btn_rm = Gtk.Button(label=ICONS["close"])
                btn_rm.get_style_context().add_class("cc-icon-btn")
                btn_rm.get_style_context().add_class("bt-mini-btn")
                btn_rm.set_tooltip_text("取消配对")
                btn_rm.set_valign(Gtk.Align.CENTER)
                btn_rm.set_sensitive(not busy)
                btn_rm.connect("clicked", lambda b, dd=d: self.on_bt_remove(dd))
                row.pack_end(btn_rm, False, False, 0)
            else:
                btn = Gtk.Button(label="配对中…" if busy else "配对")
                btn.get_style_context().add_class("bt-pill")
                btn.get_style_context().add_class("primary")
                btn.set_valign(Gtk.Align.CENTER)
                btn.set_sensitive(not busy)
                btn.connect("clicked", lambda b, dd=d: self.on_bt_pair(dd))
                row.pack_end(btn, False, False, 0)
            return row

        def refresh_bt_page(self, force=False):
            snap = self.bt.snapshot()
            self.bt_last_snapshot = snap
            adapter = snap.get("adapter") or {}
            ok = bool(snap.get("ok") and snap.get("adapter"))
            powered = bool(adapter.get("powered"))
            discovering = bool(adapter.get("discovering"))

            if not snap.get("ok"):
                sub = "蓝牙服务不可用"
            elif not snap.get("adapter"):
                sub = "未找到蓝牙适配器"
            else:
                aname = adapter.get("name") or adapter.get("alias") or "蓝牙适配器"
                st = "正在搜索…" if (powered and discovering) else ("已开启" if powered else "已关闭")
                sub = f"{aname} · {st}"
            self.lbl_bt_header_sub.set_text(self._truncate(sub, 26))

            # Power tile
            ctx_p = self.btn_bt_power.get_style_context()
            if not snap.get("ok") or not snap.get("adapter"):
                self.btn_bt_power.set_sensitive(False)
                self.ic_bt_power.set_label(ICONS["bluetooth_off"])
                if not snap.get("ok"):
                    self.t_bt_power.set_text("蓝牙不可用")
                    self.s_bt_power.set_text("无法访问 BlueZ 服务")
                else:
                    self.t_bt_power.set_text("未找到蓝牙适配器")
                    self.s_bt_power.set_text("请检查 USB 蓝牙适配器")
                ctx_p.remove_class("active")
            else:
                self.btn_bt_power.set_sensitive(not self.bt_power_busy)
                self.ic_bt_power.set_label(ICONS["bluetooth_on"] if powered else ICONS["bluetooth_off"])
                if self.bt_power_busy:
                    self.t_bt_power.set_text("正在关闭蓝牙…" if powered else "正在开启蓝牙…")
                    self.s_bt_power.set_text("请稍候")
                elif powered:
                    self.t_bt_power.set_text("蓝牙已开启")
                    self.s_bt_power.set_text("点击关闭蓝牙")
                else:
                    self.t_bt_power.set_text("蓝牙已关闭")
                    self.s_bt_power.set_text("点击开启蓝牙")
                if powered:
                    ctx_p.add_class("active")
                else:
                    ctx_p.remove_class("active")

            # Scan tile
            ctx_s = self.btn_bt_scan.get_style_context()
            self.btn_bt_scan.set_sensitive(bool(ok and powered))
            if discovering:
                self.ic_bt_scan.set_label(ICONS["bt_search"])
                self.t_bt_scan.set_text("正在搜索附近设备…")
                self.s_bt_scan.set_text("点击停止搜索")
                ctx_s.add_class("active")
            else:
                self.ic_bt_scan.set_label(ICONS["bt_search"])
                self.t_bt_scan.set_text("搜索附近设备")
                self.s_bt_scan.set_text("发现可连接的蓝牙设备" if powered else "请先开启蓝牙")
                ctx_s.remove_class("active")

            paired, nearby = [], []
            if ok and powered:
                paired, nearby = self._prepare_bt_lists(snap)
            paired_shown = paired[:4]
            nearby_shown = nearby[:5]

            sig = repr((
                snap.get("ok"), powered, discovering, snap.get("error", ""),
                tuple((d["path"], d.get("connected"), d.get("paired"), d.get("battery"),
                       d.get("name")) for d in paired_shown),
                tuple((d["path"], d.get("name"), d.get("rssi")) for d in nearby_shown),
                len(paired), len(nearby),
                tuple(sorted(self.bt_busy)),
            ))
            if not force and sig == self.bt_view_sig:
                return
            self.bt_view_sig = sig

            for child in self.box_bt_paired.get_children():
                child.destroy()
            for child in self.box_bt_nearby.get_children():
                child.destroy()
            self.lbl_bt_paired_count.set_text(str(len(paired)))
            self.lbl_bt_nearby_count.set_text(str(len(nearby)))

            if not snap.get("ok"):
                self.box_bt_paired.pack_start(self._make_empty_label(snap.get("error") or "蓝牙服务不可用"), False, False, 0)
                self.box_bt_nearby.pack_start(self._make_empty_label("—"), False, False, 0)
            elif not powered:
                self.box_bt_paired.pack_start(self._make_empty_label("开启蓝牙后显示已配对设备"), False, False, 0)
                self.box_bt_nearby.pack_start(self._make_empty_label("开启蓝牙后搜索附近设备"), False, False, 0)
            else:
                if paired_shown:
                    for d in paired_shown:
                        self.box_bt_paired.pack_start(self._make_bt_row(d, True), False, False, 0)
                    if len(paired) > len(paired_shown):
                        self.box_bt_paired.pack_start(
                            self._make_empty_label(f"还有 {len(paired) - len(paired_shown)} 个已配对设备未显示"),
                            False, False, 0)
                else:
                    self.box_bt_paired.pack_start(self._make_empty_label("暂无已配对设备"), False, False, 0)
                if nearby_shown:
                    for d in nearby_shown:
                        self.box_bt_nearby.pack_start(self._make_bt_row(d, False), False, False, 0)
                    if len(nearby) > len(nearby_shown):
                        self.box_bt_nearby.pack_start(
                            self._make_empty_label(f"还有 {len(nearby) - len(nearby_shown)} 个附近设备未显示"),
                            False, False, 0)
                else:
                    txt = "正在搜索附近设备…" if discovering else "未发现附近设备，点击上方按钮搜索"
                    self.box_bt_nearby.pack_start(self._make_empty_label(txt), False, False, 0)
            self.box_bt_paired.show_all()
            self.box_bt_nearby.show_all()

        def _bt_deferred_refresh(self):
            self.bt_view_sig = None
            self.refresh_bt_page(force=True)
            self.refresh_state()
            return False

        def on_bt_tick(self):
            if not self.is_visible:
                return True
            if self.stack.get_visible_child_name() != "bt":
                return True
            if self.bt_scan_deadline and time.monotonic() > self.bt_scan_deadline:
                self.bt_scan_deadline = 0.0
                snap = self.bt.snapshot()
                if bool((snap.get("adapter") or {}).get("discovering")):
                    self.bt.stop_discovery(lambda err: GLib.timeout_add(200, self._bt_deferred_refresh))
            self.refresh_bt_page()
            return True

        def on_bt_power_clicked(self, btn):
            if self.bt_power_busy:
                return
            snap = self.bt.snapshot()
            if not snap.get("ok") or not snap.get("adapter"):
                self._show_bt_msg("蓝牙适配器不可用", True)
                return
            powered = bool(snap["adapter"].get("powered"))
            self.bt_power_busy = True
            self.bt_view_sig = None
            self.refresh_bt_page(force=True)

            def cb(err):
                self.bt_power_busy = False
                if err:
                    self._show_bt_msg(err, True)
                else:
                    self._show_bt_msg("蓝牙已开启" if not powered else "蓝牙已关闭", False)
                GLib.timeout_add(300, self._bt_deferred_refresh)
                self.refresh_state()
                signal_waybar()

            self.bt.set_powered(not powered, cb)

        def on_bt_scan_clicked(self, btn):
            snap = self.bt.snapshot()
            if not snap.get("ok") or not snap.get("adapter"):
                self._show_bt_msg("蓝牙适配器不可用", True)
                return
            if not snap["adapter"].get("powered"):
                self._show_bt_msg("请先开启蓝牙", True)
                return
            if snap["adapter"].get("discovering"):
                self.bt_scan_deadline = 0.0

                def cb(err):
                    if err:
                        self._show_bt_msg(err, True)
                    GLib.timeout_add(250, self._bt_deferred_refresh)

                self.bt.stop_discovery(cb)
            else:
                self.bt_scan_deadline = time.monotonic() + 40.0

                def cb(err):
                    if err:
                        self.bt_scan_deadline = 0.0
                        self._show_bt_msg(err, True)
                    GLib.timeout_add(250, self._bt_deferred_refresh)

                self.bt.start_discovery(cb)

        def _bt_begin_op(self, d):
            path = d["path"]
            if path in self.bt_busy:
                return False
            self.bt_busy.add(path)
            self.bt_view_sig = None
            self.refresh_bt_page(force=True)
            return True

        def _bt_end_op(self, path, err=None, ok_msg=None):
            self.bt_busy.discard(path)
            if err:
                self._show_bt_msg(err, True)
            elif ok_msg:
                self._show_bt_msg(ok_msg, False)
            GLib.timeout_add(300, self._bt_deferred_refresh)
            self.refresh_state()
            signal_waybar()

        def on_bt_connect(self, d):
            if not self._bt_begin_op(d):
                return
            path = d["path"]
            self.bt.connect_device(path, lambda err: self._bt_end_op(path, err, None if err else "已连接"))

        def on_bt_disconnect(self, d):
            if not self._bt_begin_op(d):
                return
            path = d["path"]
            self.bt.disconnect_device(path, lambda err: self._bt_end_op(path, err, None if err else "已断开"))

        def on_bt_pair(self, d):
            if not self._bt_begin_op(d):
                return
            path = d["path"]
            self.bt.pair_device(path, lambda err: self._bt_end_op(path, err, None if err else "配对成功"))

        def on_bt_remove(self, d):
            path = d["path"]
            # Two-step confirmation to avoid accidental unpairing
            if self.bt_remove_arm != path:
                if self.bt_remove_timer:
                    GLib.source_remove(self.bt_remove_timer)
                self.bt_remove_arm = path
                shown = self._truncate(d.get("name") or d.get("address") or "该设备", 12)
                self._show_bt_msg(f"再次点击 ✕ 确认取消配对「{shown}」", False)

                def clear_arm():
                    self.bt_remove_arm = None
                    self.bt_remove_timer = None
                    return False

                self.bt_remove_timer = GLib.timeout_add_seconds(3, clear_arm)
                return
            if self.bt_remove_timer:
                GLib.source_remove(self.bt_remove_timer)
                self.bt_remove_timer = None
            self.bt_remove_arm = None
            if not self._bt_begin_op(d):
                return
            self.bt.remove_device(path, lambda err: self._bt_end_op(path, err, None if err else "已取消配对"))

        def refresh_state(self):
            self.updating_ui = True
            try:
                vol, muted = get_volume_info()
                self.scale_vol.set_value(vol)
                self.lbl_vol_val.set_text(f"{vol}%")
                if muted or vol == 0:
                    self.btn_vol_icon.set_label(ICONS["volume_mute"])
                elif vol < 35:
                    self.btn_vol_icon.set_label(ICONS["volume_low"])
                elif vol < 70:
                    self.btn_vol_icon.set_label(ICONS["volume_med"])
                else:
                    self.btn_vol_icon.set_label(ICONS["volume_high"])

                bright = get_brightness_percent()
                self.scale_bright.set_value(bright)
                self.lbl_bright_val.set_text(f"{bright}%")
                if bright < 40:
                    self.btn_bright_icon.set_label(ICONS["brightness_low"])
                elif bright < 75:
                    self.btn_bright_icon.set_label(ICONS["brightness_med"])
                else:
                    self.btn_bright_icon.set_label(ICONS["brightness_high"])

                icon, title, sub, connected = get_network_info()
                self.icon_net.set_label(icon)
                self.title_net.set_text(title)
                self.sub_net.set_text(sub)
                ctx = self.btn_net.get_style_context()
                if connected:
                    ctx.add_class("active")
                else:
                    ctx.remove_class("active")

                ctx_bt = self.btn_bt.get_style_context()
                bt_st = get_bluetooth_state()
                if not bt_st["ok"]:
                    try:
                        rf = subprocess.check_output(["rfkill", "list", "bluetooth"], text=True, stderr=subprocess.DEVNULL)
                        if "blocked: yes" in rf:
                            self.icon_bt.set_label(ICONS["bluetooth_off"])
                            self.sub_bt.set_text("已关闭")
                            ctx_bt.remove_class("active")
                        elif rf.strip():
                            self.icon_bt.set_label(ICONS["bluetooth_on"])
                            self.sub_bt.set_text("已开启")
                            ctx_bt.add_class("active")
                        else:
                            self.icon_bt.set_label(ICONS["bluetooth_off"])
                            self.sub_bt.set_text("未配置")
                            ctx_bt.remove_class("active")
                    except Exception:
                        self.icon_bt.set_label(ICONS["bluetooth_off"])
                        self.sub_bt.set_text("不可用")
                        ctx_bt.remove_class("active")
                elif not bt_st["powered"]:
                    self.icon_bt.set_label(ICONS["bluetooth_off"])
                    self.sub_bt.set_text("已关闭")
                    ctx_bt.remove_class("active")
                else:
                    self.icon_bt.set_label(ICONS["bluetooth_on"])
                    if bt_st["connected"]:
                        self.sub_bt.set_text(self._truncate(bt_st["connected"][0], 9))
                    else:
                        self.sub_bt.set_text("已开启 · 未连接")
                    ctx_bt.add_class("active")

                dnd = get_dnd_state()
                ctx_dnd = self.btn_dnd.get_style_context()
                if dnd:
                    self.sub_dnd.set_text("已静音")
                    ctx_dnd.add_class("active")
                else:
                    self.sub_dnd.set_text("接收通知")
                    ctx_dnd.remove_class("active")

                nl = get_night_light_state()
                ctx_nl = self.btn_nl.get_style_context()
                if nl:
                    self.sub_nl.set_text("暖色护眼")
                    ctx_nl.add_class("active")
                else:
                    self.sub_nl.set_text("正常色温")
                    ctx_nl.remove_class("active")

            finally:
                self.updating_ui = False

        def on_timer_tick(self):
            self.lbl_time.set_text(datetime.datetime.now().strftime("%H:%M"))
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

        def _stop_bt_scan_if_needed(self):
            if not (self.bt_scan_deadline or (self.bt_last_snapshot and (self.bt_last_snapshot.get("adapter") or {}).get("discovering"))):
                return
            self.bt_scan_deadline = 0.0
            self.bt.stop_discovery()

        def show_main_page(self):
            self._stop_bt_scan_if_needed()
            self.stack.set_visible_child_name("main")
            if self.is_visible:
                self.refresh_state()

        def show_bt_page(self):
            self.stack.set_visible_child_name("bt")
            self.bt_view_sig = None
            self.refresh_bt_page(force=True)
            if not self.is_visible:
                self.show()

        def show(self):
            now = datetime.datetime.now()
            weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            self.lbl_time.set_text(now.strftime("%H:%M"))
            self.lbl_date.set_text(f"{weekdays[now.weekday()]} {now.month}月{now.day}日")
            self.refresh_state()
            if self.stack.get_visible_child_name() == "bt":
                self.bt_view_sig = None
                self.refresh_bt_page(force=True)
            self.bg_win.show_all()
            self.win.show_all()
            self.is_visible = True

        def hide(self):
            self._stop_bt_scan_if_needed()
            self.win.hide()
            self.bg_win.hide()
            self.is_visible = False

        def toggle(self):
            if self.is_visible:
                self.hide()
            else:
                self.stack.set_visible_child_name("main")
                self.show()

        def on_key_press(self, widget, event):
            if event.keyval == Gdk.KEY_Escape:
                if self.stack.get_visible_child_name() == "bt":
                    self.show_main_page()
                else:
                    self.hide()
                return True
            return False

        def on_tile_wifi(self, btn):
            toggle_wifi()
            self.refresh_state()
            signal_waybar()

        def on_tile_bt(self, btn):
            self.show_bt_page()

        def on_tile_dnd(self, btn):
            curr = get_dnd_state()
            set_dnd_state(not curr)
            self.refresh_state()
            signal_waybar()

        def on_tile_nightlight(self, btn):
            curr = get_night_light_state()
            bright = get_brightness_percent()
            apply_screen_shader(bright, not curr)
            self.refresh_state()
            signal_waybar()

        def on_tile_clipboard(self, btn):
            self.hide()
            subprocess.Popen([
                "sh", "-c",
                "cliphist list | tofi --prompt-text 'clipboard: ' | cliphist decode | wl-copy"
            ])

        def on_tile_screenshot(self, btn):
            self.hide()
            subprocess.Popen(["spectacle", "-r"])

        def on_vol_icon_clicked(self, btn):
            toggle_volume_mute()
            self.refresh_state()
            signal_waybar()

        def on_vol_scale_changed(self, scale):
            if self.updating_ui:
                return
            val = int(scale.get_value())
            self.lbl_vol_val.set_text(f"{val}%")
            if val == 0:
                self.btn_vol_icon.set_label(ICONS["volume_mute"])
            elif val < 35:
                self.btn_vol_icon.set_label(ICONS["volume_low"])
            elif val < 70:
                self.btn_vol_icon.set_label(ICONS["volume_med"])
            else:
                self.btn_vol_icon.set_label(ICONS["volume_high"])

            if self.vol_timer_id:
                GLib.source_remove(self.vol_timer_id)

            def do_vol():
                set_volume_percent(val)
                signal_waybar()
                self.vol_timer_id = None
                return False

            self.vol_timer_id = GLib.timeout_add(40, do_vol)

        def on_bright_icon_clicked(self, btn):
            curr = get_brightness_percent()
            target = 50 if curr >= 90 else 100
            nl = get_night_light_state()
            apply_screen_shader(target, nl)
            self.refresh_state()
            signal_waybar()

        def on_bright_scale_changed(self, scale):
            if self.updating_ui:
                return
            val = int(scale.get_value())
            self.lbl_bright_val.set_text(f"{val}%")
            if val < 40:
                self.btn_bright_icon.set_label(ICONS["brightness_low"])
            elif val < 75:
                self.btn_bright_icon.set_label(ICONS["brightness_med"])
            else:
                self.btn_bright_icon.set_label(ICONS["brightness_high"])

            if self.bright_timer_id:
                GLib.source_remove(self.bright_timer_id)

            def do_bright():
                nl = get_night_light_state()
                apply_screen_shader(val, nl)
                signal_waybar()
                self.bright_timer_id = None
                return False

            self.bright_timer_id = GLib.timeout_add(50, do_bright)

        def on_open_settings(self, btn):
            self.hide()
            subprocess.Popen(["ghostty", "-e", "nmtui"])

        def launch_app(self, app):
            self.hide()
            subprocess.Popen([app])

        def on_toggle_float(self, btn):
            self.hide()
            subprocess.run(["hyprctl", "dispatch", "hl.dsp.window.float({ action = 'toggle' })"], capture_output=True)

        def on_toggle_stash(self, btn):
            self.hide()
            subprocess.run(["/home/unifyz/.config/hypr/scripts/stash_window.sh", "hide"], capture_output=True)

        def exec_action(self, cmd):
            self.hide()
            subprocess.run(cmd.split(), capture_output=True)

    app = ControlCenterApp()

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
                data = conn.recv(128).decode("utf-8").strip().lower()
                if data == "toggle":
                    GLib.idle_add(app.toggle)
                    conn.sendall(b"ok\n")
                elif data == "show":
                    GLib.idle_add(app.show)
                    conn.sendall(b"ok\n")
                elif data == "hide":
                    GLib.idle_add(app.hide)
                    conn.sendall(b"ok\n")
                elif data == "bt":
                    GLib.idle_add(app.show_bt_page)
                    conn.sendall(b"ok\n")
                elif data == "status":
                    res = get_status_json() + "\n"
                    conn.sendall(res.encode("utf-8"))
                else:
                    conn.sendall(b"unknown\n")
                conn.close()
            except Exception:
                break

    t = threading.Thread(target=socket_listener, daemon=True)
    t.start()

    Gtk.main()

def client_send(cmd):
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
        print("Usage: control_center.py [toggle|show|hide|bt|status|daemon]")
        return

    arg = sys.argv[1].lower()

    if arg == "status":
        print(get_status_json())
        return

    if arg in ("toggle", "show", "hide", "bt"):
        ok, _ = client_send(arg)
        if not ok and arg != "hide":
            script_path = os.path.abspath(__file__)
            cmd = [sys.executable, script_path, "daemon", "--bt" if arg == "bt" else "--show"]
            subprocess.Popen(cmd)
        return

    if arg == "daemon":
        start_vis = False
        if "--bt" in sys.argv:
            start_vis = "bt"
        elif "--show" in sys.argv:
            start_vis = True
        run_gui_daemon(start_visible=start_vis)

if __name__ == "__main__":
    main()
