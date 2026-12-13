#!/usr/bin/env python3
import subprocess
import time

SERVICE = "waybar.service"
GRACE_SECONDS = 12
CHECK_SECONDS = 2

def surface_present():
    try:
        out = subprocess.run(["hyprctl", "layers"], capture_output=True, text=True, timeout=3).stdout
    except Exception:
        return True
    return "namespace: waybar" in out

def service_active():
    return subprocess.run(["systemctl", "--user", "is-active", "--quiet", SERVICE]).returncode == 0

def restart(reason):
    subprocess.run(["systemctl", "--user", "reset-failed", SERVICE], capture_output=True)
    subprocess.run(["systemctl", "--user", "restart", SERVICE], capture_output=True)
    print("waybar surface lost ({}), restarted".format(reason), flush=True)

def main():
    started = time.monotonic()
    missing_since = None
    while True:
        time.sleep(CHECK_SECONDS)
        if not service_active():
            missing_since = None
            continue
        if surface_present():
            missing_since = None
            continue
        if time.monotonic() - started < GRACE_SECONDS:
            continue
        if missing_since is None:
            missing_since = time.monotonic()
            continue
        if time.monotonic() - missing_since >= 6:
            restart("process alive, no layer surface")
            missing_since = None
            started = time.monotonic()

if __name__ == "__main__":
    main()
