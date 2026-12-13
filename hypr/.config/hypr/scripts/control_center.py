#!/usr/bin/env python3
import os
import sys
import glob
import json
import socket
import subprocess
import threading
import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)
import md3_tokens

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

def is_bluetooth_active():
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

    text = "  ".join(icons)

    tooltip_lines = [
        "󰒓 控制中心 (点击打开，或按 Super+A)",
        f"• 网络: {net_title} ({net_sub})",
        f"• 蓝牙: {'开启' if bt_active else '未开启'}",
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

            container.pack_start(header_box, False, False, 0)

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

            container.pack_start(grid, False, False, 0)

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

            container.pack_start(vol_box, False, False, 0)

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

            container.pack_start(bright_box, False, False, 0)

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

            container.pack_start(apps_box, False, False, 0)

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

            container.pack_start(footer, False, False, 0)

            self.win.add(container)

            self.refresh_state()

            GLib.timeout_add_seconds(2, self.on_timer_tick)
            GLib.timeout_add_seconds(3, self.check_theme)

            if start_visible:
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
                    self.sub_bt.set_text("不可用")
                    ctx_bt.remove_class("active")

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

        def show(self):
            now = datetime.datetime.now()
            weekdays = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
            self.lbl_time.set_text(now.strftime("%H:%M"))
            self.lbl_date.set_text(f"{weekdays[now.weekday()]} {now.month}月{now.day}日")
            self.refresh_state()
            self.bg_win.show_all()
            self.win.show_all()
            self.is_visible = True

        def hide(self):
            self.win.hide()
            self.bg_win.hide()
            self.is_visible = False

        def toggle(self):
            if self.is_visible:
                self.hide()
            else:
                self.show()

        def on_key_press(self, widget, event):
            if event.keyval == Gdk.KEY_Escape:
                self.hide()
                return True
            return False

        def on_tile_wifi(self, btn):
            toggle_wifi()
            self.refresh_state()
            signal_waybar()

        def on_tile_bt(self, btn):
            try:
                rf = subprocess.check_output(["rfkill", "list", "bluetooth"], text=True, stderr=subprocess.DEVNULL)
                if "blocked: yes" in rf:
                    subprocess.run(["rfkill", "unblock", "bluetooth"], capture_output=True)
                else:
                    subprocess.run(["rfkill", "block", "bluetooth"], capture_output=True)
            except Exception:
                pass
            self.refresh_state()
            signal_waybar()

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
        print("Usage: control_center.py [toggle|show|hide|status|daemon]")
        return

    arg = sys.argv[1].lower()

    if arg == "status":
        print(get_status_json())
        return

    if arg in ("toggle", "show", "hide"):
        ok, _ = client_send(arg)
        if not ok:
            script_path = os.path.abspath(__file__)
            subprocess.Popen([sys.executable, script_path, "daemon", "--show"])
        return

    if arg == "daemon":
        start_vis = "--show" in sys.argv
        run_gui_daemon(start_visible=start_vis)

if __name__ == "__main__":
    main()
