"""Wi-Fi for the knob: load /secrets.json, scan, connect - without blocking the UI.

secrets.json (on the board, never in git):
    {"wifi": [{"ssid": "HomeNetwork", "password": "..."},
              {"ssid": "Phone hotspot", "password": "..."}]}

Connector.step() must be called repeatedly (from a tick). It does one short piece of
work per call, except scan(), which blocks for a second or two. The ESP32-S3 only does
2.4 GHz, so a 5 GHz-only network will never show up in the scan.
"""
import json
import time
import network

SECRETS_PATH = "/secrets.json"
PRE_SCAN_MS = 400            # lets the "Scanning..." message reach the screen first
CONNECT_TIMEOUT_MS = 15000

# Statuses that mean "gave up" (only the constants this build has)
_FAIL = tuple(
    getattr(network, n) for n in (
        "STAT_WRONG_PASSWORD", "STAT_NO_AP_FOUND", "STAT_ASSOC_FAIL",
        "STAT_HANDSHAKE_TIMEOUT", "STAT_CONNECT_FAIL",
    ) if hasattr(network, n)
)


def load_networks(path=SECRETS_PATH):
    """Return (networks, error). networks = [{"ssid": ..., "password": ...}, ...]."""
    try:
        with open(path) as f:
            data = json.load(f)
    except OSError:
        return [], "No /secrets.json on the board"
    except ValueError:
        return [], "secrets.json is not valid JSON"
    if not isinstance(data, dict):
        return [], "secrets.json has the wrong format"
    nets = []
    for entry in data.get("wifi", []):
        ssid = entry.get("ssid")
        if ssid:
            nets.append({"ssid": ssid, "password": entry.get("password", "")})
    if not nets:
        return [], "No Wi-Fi networks in secrets.json"
    return nets, None


class Connector:
    def __init__(self, networks, on_status):
        self.networks = networks
        self.on_status = on_status
        self.wlan = network.WLAN(network.STA_IF)
        self.state = "idle"
        self.candidates = []
        self.ssid = None
        self.ip = None
        self.done = False
        self.ok = False
        self._t = 0

    def _say(self, text):
        print("wifi:", text)
        self.on_status(text)

    def start(self):
        try:
            network.hostname("knob")
        except Exception:
            pass
        self.wlan.active(True)
        self._say("Scanning Wi-Fi...")
        self._t = time.ticks_ms()
        self.state = "pre_scan"

    def step(self):
        if self.done:
            return
        now = time.ticks_ms()
        if self.state == "pre_scan":
            if time.ticks_diff(now, self._t) >= PRE_SCAN_MS:
                self._scan()
        elif self.state == "connecting":
            self._check(now)

    def _scan(self):
        try:
            found = self.wlan.scan()
        except OSError:
            found = []
        known = {n["ssid"] for n in self.networks}
        best = {}
        for item in found:
            try:
                ssid = item[0].decode()
            except UnicodeError:
                continue
            if ssid in known:
                rssi = item[3]
                if ssid not in best or rssi > best[ssid]:
                    best[ssid] = rssi
        # strongest known network first
        self.candidates = sorted(best, key=lambda s: best[s], reverse=True)
        if not self.candidates:
            self._finish(False, "No known network in range")
        else:
            self._try_next()

    def _try_next(self):
        ssid = self.candidates.pop(0)
        password = ""
        for n in self.networks:
            if n["ssid"] == ssid:
                password = n.get("password", "")
        self.ssid = ssid
        self._say("Connecting to " + ssid)
        try:
            self.wlan.disconnect()
        except OSError:
            pass
        self.wlan.connect(ssid, password)
        self._t = time.ticks_ms()
        self.state = "connecting"

    def _check(self, now):
        if self.wlan.isconnected():
            self.ip = self.wlan.ifconfig()[0]
            print("wifi: ip", self.ip)
            self._finish(True, "Connected: " + self.ssid)
            return
        failed = self.wlan.status() in _FAIL
        if failed or time.ticks_diff(now, self._t) >= CONNECT_TIMEOUT_MS:
            if self.candidates:
                self._try_next()
            else:
                self._finish(False, "Could not connect to " + self.ssid)

    def _finish(self, ok, text):
        self.ok = ok
        self.done = True
        self.state = "done"
        self._say(text)
