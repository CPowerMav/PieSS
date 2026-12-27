#!/usr/bin/env python3
"""
WiFi Configuration Portal for PieSS
Handles network scanning and connection with proper AP mode management.

Status LEDs while the portal is running:
  - Red 30-minute LED blinking (0.5s on/off): setup mode, waiting for the user
  - Direction LEDs circling N -> E -> S -> W: scanning or connecting
"""

import os
import re
import signal
import subprocess
import sys
import threading
import time
from datetime import datetime

from flask import Flask, jsonify, render_template, request, send_file

APP_HOST = "0.0.0.0"
APP_PORT = 8080
WIFI_IFACE = "wlan0"
AP_ADDRESS = "192.168.4.1/24"
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BOOT_SCAN_FILE = "/run/piess-networks"  # Written by boot_decider.sh
LOGO_PATH = os.path.join(BASE_DIR, "templates", "logo.png")

RED_LED_PIN = 22
DIRECTION_LED_PINS = [5, 6, 13, 12]  # North, East, South, West

app = Flask(__name__, template_folder="templates")

# Scanning and connecting both take the access point down, so only one of them
# may run at a time.
radio_lock = threading.Lock()

scan_cache = {"networks": [], "timestamp": None}
jobs_done = 0       # Counts finished scans and connection attempts
scan_failed = False
last_result = None  # (ok, message) from the most recent connection attempt


# ----------------------------
# STATUS LEDS
# ----------------------------

class StatusLeds(threading.Thread):
    """Shows the portal state. LED trouble never stops the portal working."""

    def __init__(self):
        super().__init__(daemon=True)
        self.mode = "waiting"  # waiting, busy or off
        self.red = None
        self.directions = []

    def connect(self):
        os.environ.setdefault("GPIOZERO_PIN_FACTORY", "pigpio")
        from gpiozero import LED
        self.red = LED(RED_LED_PIN)
        self.directions = [LED(pin) for pin in DIRECTION_LED_PINS]

    def all_off(self):
        for led in [self.red, *self.directions]:
            if led is not None:
                led.off()

    def run(self):
        try:
            self.connect()
            step = 0
            while True:
                mode = self.mode
                self.red.value = mode == "waiting" and step % 8 < 4
                for i, led in enumerate(self.directions):
                    led.value = mode == "busy" and step % 4 == i
                step += 1
                time.sleep(0.125)
        except Exception as exc:
            print(f"[wifi_portal] Status LEDs unavailable: {exc}")


leds = StatusLeds()


# ----------------------------
# NETWORK HELPERS
# ----------------------------

def run_cmd(cmd, timeout=30):
    """Run a command with sudo and return (returncode, stdout, stderr).

    Every command used here must be allowed in conf/sudoers_config.sh.
    """
    try:
        result = subprocess.run(["sudo", "-n"] + cmd, capture_output=True,
                                text=True, timeout=timeout)
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except subprocess.TimeoutExpired:
        return 1, "", "Command timed out"
    except OSError as exc:
        return 1, "", str(exc)


def split_nmcli(line):
    """Split 'nmcli -t' output, which writes a literal ':' as '\\:'."""
    return [re.sub(r"\\(.)", r"\1", part)
            for part in re.split(r"(?<!\\):", line)]


def stop_ap_mode():
    """Take the access point down so wlan0 can scan or connect."""
    print("[wifi_portal] Stopping AP mode...")
    run_cmd(["systemctl", "stop", "hostapd"])
    run_cmd(["systemctl", "stop", "dnsmasq"])
    run_cmd(["ip", "addr", "del", AP_ADDRESS, "dev", WIFI_IFACE])
    time.sleep(2)


def start_ap_mode():
    """Bring the access point back up."""
    print("[wifi_portal] Restarting AP mode...")
    run_cmd(["ip", "addr", "add", AP_ADDRESS, "dev", WIFI_IFACE])
    run_cmd(["systemctl", "start", "dnsmasq"])
    time.sleep(1)
    run_cmd(["systemctl", "start", "hostapd"])
    time.sleep(3)
    print("[wifi_portal] AP mode restarted")


def list_networks():
    """Scan and return nearby networks, strongest first. AP must be down.

    A scan fills in over several seconds, so keep looking until no new
    networks have appeared for a while.
    """
    networks = []
    unchanged = 0
    for _ in range(10):
        run_cmd(["nmcli", "dev", "wifi", "rescan"], timeout=20)
        time.sleep(2)
        rc, out, err = run_cmd(["nmcli", "-t", "-f",
                                "IN-USE,SSID,SIGNAL,SECURITY",
                                "dev", "wifi", "list"])
        if rc != 0:
            raise RuntimeError(err or out or "nmcli failed")
        latest = parse_networks(out)
        unchanged = unchanged + 1 if len(latest) <= len(networks) else 0
        if len(latest) >= len(networks):
            networks = latest
        if networks and unchanged >= 3:
            break
    return networks


def load_boot_scan():
    """Use the network list saved just before the access point started."""
    try:
        with open(BOOT_SCAN_FILE, encoding="utf-8", errors="replace") as f:
            scan_cache["networks"] = parse_networks(f.read())
        scan_cache["timestamp"] = datetime.now()
        print(f"[wifi_portal] {len(scan_cache['networks'])} networks "
              "found before setup mode started")
    except OSError as exc:
        print(f"[wifi_portal] No saved network list ({exc})")


def parse_networks(out):
    """Turn 'nmcli -t' network lines into a list, strongest first."""
    best = {}
    for line in out.splitlines():
        parts = split_nmcli(line)
        if len(parts) < 4 or not parts[1]:
            continue  # Skip hidden networks; they can be typed in by hand
        in_use, ssid, signal_text, security = parts[:4]
        strength = int(signal_text) if signal_text.isdigit() else 0
        if ssid not in best or strength > best[ssid]["signal"]:
            best[ssid] = {"ssid": ssid, "signal": strength,
                          "security": security or "Open",
                          "in_use": in_use.strip() == "*"}
    return sorted(best.values(), key=lambda n: (-n["signal"], n["ssid"].lower()))


def saved_connections():
    """Return the ids of all saved NetworkManager connections."""
    rc, out, _ = run_cmd(["nmcli", "-t", "-f", "UUID", "connection", "show"])
    return set(out.split()) if rc == 0 else None


def is_connected():
    rc, out, _ = run_cmd(["nmcli", "-t", "-f", "DEVICE,STATE", "dev", "status"])
    return rc == 0 and [WIFI_IFACE, "connected"] in [
        split_nmcli(line)[:2] for line in out.splitlines()]


def scan_job():
    """Background scan. The caller must hold radio_lock; released here."""
    global jobs_done, scan_failed
    scan_failed = True
    leds.mode = "busy"
    try:
        stop_ap_mode()
        try:
            scan_cache["networks"] = list_networks()
            scan_cache["timestamp"] = datetime.now()
            scan_failed = False
            print(f"[wifi_portal] Found {len(scan_cache['networks'])} networks")
        finally:
            start_ap_mode()
    except Exception as exc:
        print(f"[wifi_portal] Scan error: {exc}")
    finally:
        leds.mode = "waiting"
        jobs_done += 1
        radio_lock.release()


def connect_job(ssid, password):
    """Background connection. The caller must hold radio_lock; released here."""
    global last_result, jobs_done
    leds.mode = "busy"
    time.sleep(1)  # Let the "Connecting" page reach the phone first
    ok, message = False, "Unexpected error"
    try:
        stop_ap_mode()
        before = saved_connections()
        visible = {n["ssid"] for n in list_networks()}

        cmd = ["nmcli", "dev", "wifi", "connect", ssid, "ifname", WIFI_IFACE]
        if password:
            cmd += ["password", password]
        if ssid not in visible:
            cmd += ["hidden", "yes"]
        print(f"[wifi_portal] Connecting to '{ssid}'...")
        rc, out, err = run_cmd(cmd, timeout=60)
        time.sleep(2)
        ok = rc == 0 and is_connected()
        reason = err or out or "unknown error"
        if "secrets" in reason.lower() or "security" in reason.lower():
            reason = "the password is probably wrong. Please try again."
        message = (f"Connected to {ssid}." if ok else
                   f"Could not connect to {ssid}: {reason}")

        if not ok and before is not None:
            # Don't leave a profile with a wrong password behind
            for uuid in (saved_connections() or set()) - before:
                run_cmd(["nmcli", "connection", "delete", uuid])
    except Exception as exc:
        message = f"Could not connect to {ssid}: {exc}"

    print(f"[wifi_portal] {message}")
    last_result = (ok, message)
    try:
        if ok:
            leds.mode = "off"
            # Same path as a normal boot: sees the network, stops this portal
            # and starts the ISS tracker.
            rc, out, err = run_cmd(["systemctl", "--no-block", "restart",
                                    "boot_decider.service"])
            if rc != 0:
                print(f"[wifi_portal] Could not start the tracker, "
                      f"please reboot: {err or out}")
        else:
            start_ap_mode()
            leds.mode = "waiting"
    finally:
        jobs_done += 1
        radio_lock.release()


# ----------------------------
# WEB PAGES
# ----------------------------

@app.after_request
def no_browser_cache(response):
    """Phones must never show an old copy of the setup page."""
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/")
def index():
    """Main portal page - shows cached scan results if available."""
    notice = None
    if last_result and not last_result[0]:
        notice = last_result[1]
    elif scan_failed:
        notice = "The scan did not work. Please press Refresh list again."
    elif scan_cache["timestamp"]:
        age = (datetime.now() - scan_cache["timestamp"]).total_seconds()
        if age > 1800:
            notice = (f"Scan results are {int(age / 60)} minutes old. "
                      "Press Refresh for current networks.")
    return render_template("wifi_portal.html",
                           networks=scan_cache["networks"], scan_error=notice,
                           jobs_done=jobs_done)


@app.route("/scan")
def scan():
    """Start a background scan."""
    if not radio_lock.acquire(blocking=False):
        return jsonify({"ok": False, "message": "PieSS is already busy. "
                        "Please wait 15 seconds and reload this page."})
    threading.Thread(target=scan_job, daemon=True).start()
    return jsonify({"ok": True})


@app.route("/results")
def results():
    """Current scan results as JSON."""
    stamp = scan_cache["timestamp"]
    return jsonify({"ok": True, "networks": scan_cache["networks"],
                    "scanning": radio_lock.locked(), "jobs_done": jobs_done,
                    "timestamp": stamp.isoformat() if stamp else None})


@app.route("/connect", methods=["POST"])
def connect():
    """Start connecting. The page is sent first because the AP then drops."""
    ssid = request.form.get("ssid", "")
    password = request.form.get("password", "")
    if not ssid.strip():
        return render_template("wifi_result.html", state="failed",
                               message="Please enter a Wi-Fi name.")
    if not radio_lock.acquire(blocking=False):
        return render_template("wifi_result.html", state="failed",
                               message="PieSS is busy. Please try again in 15 seconds.")
    threading.Thread(target=connect_job, args=(ssid, password),
                     daemon=True).start()
    return render_template("wifi_result.html", state="connecting", ssid=ssid,
                           jobs_done=jobs_done)


@app.route("/logo.png")
def logo():
    """Serve the logo image."""
    if os.path.exists(LOGO_PATH):
        return send_file(LOGO_PATH, mimetype="image/png")
    return "Logo not found", 404


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    load_boot_scan()
    leds.start()
    print(f"[wifi_portal] Starting on {APP_HOST}:{APP_PORT}")
    try:
        app.run(host=APP_HOST, port=APP_PORT, debug=False)
    finally:
        leds.mode = "off"
        time.sleep(0.3)
        leds.all_off()
