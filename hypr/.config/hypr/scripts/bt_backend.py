#!/usr/bin/env python3
"""BlueZ D-Bus backend for the Hyprland control center Bluetooth page."""
import os
import subprocess

try:
    import dbus
    import dbus.service
    import dbus.mainloop.glib
    HAS_DBUS = True
except Exception:
    HAS_DBUS = False

BLUEZ = "org.bluez"
OM_IFACE = "org.freedesktop.DBus.ObjectManager"
ADAPTER_IFACE = "org.bluez.Adapter1"
DEVICE_IFACE = "org.bluez.Device1"
BATTERY_IFACE = "org.bluez.Battery1"
PROPS_IFACE = "org.freedesktop.DBus.Properties"
AGENT_IFACE = "org.bluez.Agent1"
AGENT_PATH = "/org/unifyz/controlcenter/btagent"

# Friendly device icon mapping (Nerd Font / MDI glyphs)
DEVICE_ICONS = {
    "audio-headset": "󰋋",
    "audio-headphones": "󰋋",
    "audio-speakers": "󰓃",
    "audio-card": "󰓃",
    "phone": "󰏲",
    "computer": "󰟀",
    "video-display": "󰍹",
    "input-keyboard": "󰌌",
    "input-mouse": "󰍽",
    "input-gaming": "󰊴",
    "printer": "󰐎",
    "camera": "󰄄",
    "network-wireless": "󰤨",
}


def friendly_error(err):
    s = str(err or "").strip()
    low = s.lower()
    if "alreadyexists" in low or "already exists" in low or "already paired" in low:
        return "设备已配对"
    if "page-timeout" in low:
        return "连接超时：耳机未响应（请确保耳机已唤醒并靠近适配器）"
    if "key-missing" in low:
        return "配对密钥缺失，请取消配对后重新配对"
    if "authentication rejected" in low or "authenticationrejected" in low:
        return "配对被设备拒绝"
    if "authentication failed" in low or "authenticationfailed" in low:
        return "认证失败，请重试"
    if "authentication canceled" in low or "authenticationcanceled" in low:
        return "配对已取消"
    if "authentication timeout" in low or "authenticationtimeout" in low:
        return "配对超时"
    if "inprogress" in low or "in progress" in low:
        return "操作正在进行，请稍候"
    if "notready" in low or "not available" in low or "notready" in low:
        return "蓝牙适配器尚未就绪"
    if "not permitted" in low or "not authorized" in low or "access denied" in low:
        return "权限不足"
    if "doesnotexist" in low or "does not exist" in low:
        return "设备不存在"
    if "connection attempt failed" in low or "create-socket" in low:
        return "连接失败，请重试"
    if "not supported" in low:
        return "设备不支持该操作"
    if "profile-unavailable" in low:
        return "未找到可用的音频配置"
    if s.startswith("org.") or ":" in s and "Error" in s:
        # strip dbus error prefix
        try:
            s = s.split(": ", 1)[1]
        except Exception:
            pass
    return s or "操作失败"


if HAS_DBUS:
    class _Agent(dbus.service.Object):
        """Auto-accepting pairing agent (Just Works / numeric confirmation)."""

        @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
        def Release(self):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
        def DisplayPinCode(self, device, pincode):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="s")
        def RequestPinCode(self, device):
            return "0000"

        @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="u")
        def RequestPasskey(self, device):
            return dbus.UInt32(0)

        @dbus.service.method(AGENT_IFACE, in_signature="ouq", out_signature="")
        def DisplayPasskey(self, device, passkey, entered):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="ou", out_signature="")
        def RequestConfirmation(self, device, passkey):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="o", out_signature="")
        def RequestAuthorization(self, device):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="os", out_signature="")
        def AuthorizeService(self, device, uuid):
            pass

        @dbus.service.method(AGENT_IFACE, in_signature="", out_signature="")
        def Cancel(self):
            pass


class BluetoothBackend:
    def __init__(self, gui=False):
        self.gui = gui
        self.bus = None
        self._agent = None
        self._agent_ok = False
        self._agent_tried = False
        if not HAS_DBUS:
            return
        try:
            self.bus = dbus.SystemBus()
        except Exception:
            self.bus = None

    # ------------------------------------------------------------------ util
    def _managed_objects(self, timeout=2.0):
        if not self.bus:
            return {}
        om = dbus.Interface(
            self.bus.get_object(BLUEZ, "/", introspect=False), OM_IFACE
        )
        return om.GetManagedObjects(timeout=timeout)

    def _adapter_path(self, objects=None):
        objects = objects if objects is not None else self._managed_objects()
        if "/org/bluez/hci0" in objects and ADAPTER_IFACE in objects["/org/bluez/hci0"]:
            return "/org/bluez/hci0"
        for path, ifaces in objects.items():
            if ADAPTER_IFACE in ifaces:
                return path
        return None

    def _ensure_agent(self):
        if not self.gui or not self.bus:
            return False
        if self._agent_ok:
            return True
        if self._agent_tried and self._agent is not None:
            # agent object registered but registration previously failed; retry
            pass
        try:
            if self._agent is None:
                self._agent = _Agent(self.bus, AGENT_PATH)
            amgr = dbus.Interface(
                self.bus.get_object(BLUEZ, "/org/bluez", introspect=False),
                "org.bluez.AgentManager1",
            )
            try:
                amgr.RegisterAgent(AGENT_PATH, "KeyboardDisplay", timeout=2)
            except Exception as e:
                if "AlreadyExists" not in str(e) and "Already exists" not in str(e):
                    raise
            try:
                amgr.RequestDefaultAgent(AGENT_PATH, timeout=2)
            except Exception as e:
                if "AlreadyExists" not in str(e) and "Already exists" not in str(e):
                    raise
            self._agent_ok = True
        except Exception:
            self._agent_ok = False
        self._agent_tried = True
        return self._agent_ok

    # --------------------------------------------------------------- snapshot
    def snapshot(self):
        """Return {'ok', 'adapter', 'devices', 'error'} using blocking D-Bus."""
        res = {"ok": False, "adapter": None, "devices": [], "error": ""}
        if not self.bus:
            res["error"] = "无法连接系统 D-Bus"
            return res
        try:
            objs = self._managed_objects(timeout=2.5)
        except Exception as e:
            res["error"] = str(e)
            return res
        adapter_path = self._adapter_path(objs)
        res["ok"] = True
        if not adapter_path:
            res["error"] = "未找到蓝牙适配器"
            return res
        a = objs[adapter_path].get(ADAPTER_IFACE, {})
        res["adapter"] = {
            "path": adapter_path,
            "address": str(a.get("Address", "")),
            "name": str(a.get("Name", "") or a.get("Alias", "")),
            "alias": str(a.get("Alias", "")),
            "powered": bool(a.get("Powered", False)),
            "discovering": bool(a.get("Discovering", False)),
            "pairable": bool(a.get("Pairable", False)),
            "connectable": bool(a.get("Connectable", False)),
        }
        devices = []
        for path, ifaces in objs.items():
            if DEVICE_IFACE not in ifaces:
                continue
            d = ifaces[DEVICE_IFACE]
            battery = None
            if BATTERY_IFACE in ifaces:
                try:
                    battery = int(ifaces[BATTERY_IFACE].get("Percentage"))
                except Exception:
                    battery = None
            rssi = d.get("RSSI")
            try:
                rssi = int(rssi) if rssi is not None else None
            except Exception:
                rssi = None
            cls = d.get("Class")
            try:
                cls = int(cls) if cls is not None else None
            except Exception:
                cls = None
            devices.append({
                "path": path,
                "adapter": str(d.get("Adapter", adapter_path)),
                "address": str(d.get("Address", "")),
                "address_type": str(d.get("AddressType", "")),
                "name": str(d.get("Name", "") or d.get("Alias", "")),
                "alias": str(d.get("Alias", "")),
                "icon": str(d.get("Icon", "")),
                "class": cls,
                "paired": bool(d.get("Paired", False)),
                "bonded": bool(d.get("Bonded", False)),
                "trusted": bool(d.get("Trusted", False)),
                "connected": bool(d.get("Connected", False)),
                "rssi": rssi,
                "services_resolved": bool(d.get("ServicesResolved", False)),
                "uuids": [str(u)[4:8].lower() for u in d.get("UUIDs", [])],
                "battery": battery,
                "legacy_pairing": bool(d.get("LegacyPairing", False)),
            })
        res["devices"] = devices
        return res

    # -------------------------------------------------------------- operations
    def _adapter_ifaces(self):
        try:
            objects = self._managed_objects(timeout=2)
            apath = self._adapter_path(objects)
            if not apath:
                return None, None
            # introspect=True gives dbus-python the signatures needed for Properties.Set
            obj = self.bus.get_object(BLUEZ, apath)
            return dbus.Interface(obj, ADAPTER_IFACE), dbus.Interface(obj, PROPS_IFACE)
        except Exception:
            return None, None

    def set_powered(self, on, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        def fail(e):
            done(friendly_error(e))

        if not self.bus:
            done("蓝牙服务不可用")
            return
        ad, props = self._adapter_ifaces()
        if props is None:
            done("未找到蓝牙适配器")
            return
        if on:
            # Make sure rfkill isn't soft-blocking the adapter
            try:
                subprocess.run(["rfkill", "unblock", "bluetooth"], capture_output=True)
            except Exception:
                pass
        try:
            props.Set(
                ADAPTER_IFACE,
                "Powered",
                dbus.Boolean(bool(on)),
                timeout=8,
                reply_handler=lambda: done(None),
                error_handler=lambda e: fail(e),
            )
        except Exception as e:
            fail(e)

    def start_discovery(self, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        if not self.bus:
            done("蓝牙服务不可用")
            return
        ad, props = self._adapter_ifaces()
        if ad is None:
            done("未找到蓝牙适配器")
            return

        def on_err(e):
            msg = str(e)
            if "InProgress" in msg or "Already" in msg:
                done(None)
            else:
                done(friendly_error(e))

        try:
            ad.StartDiscovery(timeout=5, reply_handler=lambda: done(None), error_handler=on_err)
        except Exception as e:
            on_err(e)

    def stop_discovery(self, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        if not self.bus:
            done("蓝牙服务不可用")
            return
        ad, props = self._adapter_ifaces()
        if ad is None:
            done(None)
            return
        try:
            ad.StopDiscovery(timeout=5, reply_handler=lambda: done(None),
                             error_handler=lambda e: done(None))
        except Exception:
            done(None)

    def _device_props(self, path):
        # introspect=True gives dbus-python the signatures needed for Properties.Set
        obj = self.bus.get_object(BLUEZ, path)
        return dbus.Interface(obj, DEVICE_IFACE), dbus.Interface(obj, PROPS_IFACE)

    def connect_device(self, path, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        if not self.bus:
            done("蓝牙服务不可用")
            return
        try:
            dev, props = self._device_props(path)
            dev.Connect(
                timeout=22,
                reply_handler=lambda: done(None),
                error_handler=lambda e: done(friendly_error(e)),
            )
        except Exception as e:
            done(friendly_error(e))

    def disconnect_device(self, path, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        if not self.bus:
            done("蓝牙服务不可用")
            return
        try:
            dev, props = self._device_props(path)
            dev.Disconnect(
                timeout=6,
                reply_handler=lambda: done(None),
                error_handler=lambda e: done(friendly_error(e)),
            )
        except Exception as e:
            done(friendly_error(e))

    def pair_device(self, path, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        if not self.bus:
            done("蓝牙服务不可用")
            return
        self._ensure_agent()
        try:
            dev, props = self._device_props(path)
        except Exception as e:
            done(friendly_error(e))
            return

        def after_pair_ok():
            try:
                props.Set(DEVICE_IFACE, "Trusted", dbus.Boolean(True), timeout=3)
            except Exception:
                pass
            # Some devices connect automatically during pairing; otherwise connect now.
            try:
                def on_conn_ok():
                    done(None)

                def on_conn_err(e):
                    # Pairing itself succeeded; connection will be retried by UI/BlueZ
                    done(None)

                dev.Connect(timeout=18, reply_handler=on_conn_ok, error_handler=on_conn_err)
            except Exception:
                done(None)

        def on_pair_err(e):
            msg = str(e)
            if "AlreadyExists" in msg or "Already Exists" in msg or "Already Paired" in msg:
                after_pair_ok()
            else:
                done(friendly_error(e))

        try:
            dev.Pair(
                timeout=35,
                reply_handler=after_pair_ok,
                error_handler=on_pair_err,
            )
        except Exception as e:
            on_pair_err(e)

    def remove_device(self, path, callback=None):
        def done(err=None):
            if callback:
                callback(err)

        if not self.bus:
            done("蓝牙服务不可用")
            return
        ad, props = self._adapter_ifaces()
        if ad is None:
            done("未找到蓝牙适配器")
            return
        try:
            ad.RemoveDevice(
                dbus.ObjectPath(path),
                timeout=6,
                reply_handler=lambda: done(None),
                error_handler=lambda e: done(friendly_error(e)),
            )
        except Exception as e:
            done(friendly_error(e))


def sync_snapshot():
    """Convenience for non-GUI callers (waybar status)."""
    try:
        return BluetoothBackend(gui=False).snapshot()
    except Exception as e:
        return {"ok": False, "adapter": None, "devices": [], "error": str(e)}


def summarize(snapshot):
    """Return (powered, connected_names, adapter_name, discovering)."""
    if not snapshot or not snapshot.get("ok") or not snapshot.get("adapter"):
        return False, [], "", False
    a = snapshot["adapter"]
    names = [d["name"] for d in snapshot.get("devices", []) if d.get("connected") and d.get("name")]
    return bool(a.get("powered")), names, a.get("name") or a.get("alias") or "", bool(a.get("discovering"))
