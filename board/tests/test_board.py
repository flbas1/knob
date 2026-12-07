#!/usr/bin/env python3
"""Tests for the board code, run on a normal computer:  python3 tests/test_board.py

MicroPython-only pieces are faked: time.ticks_*, and (for the media app) the lvgl module.
PyYAML is optional; when present the YAML reader is compared against it.
"""
import calendar
import json
import os
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(ROOT, "board"))
sys.path.insert(0, os.path.join(ROOT, "board", "apps"))

# ---- MicroPython time shims ----
time.ticks_ms = lambda: int(time.monotonic() * 1000) & 0x3FFFFFFF
time.ticks_diff = lambda a, b: a - b
time.ticks_add = lambda a, b: a + b
time.sleep_ms = lambda ms: time.sleep(ms / 1000)

# MicroPython's sys.print_exception(e[, file]) does not exist in CPython
import traceback  # noqa: E402
if not hasattr(sys, "print_exception"):
    sys.print_exception = lambda e, f=None: traceback.print_exception(type(e), e, e.__traceback__, file=f)

import net, ma, ha, creds, miniyaml  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print("ok  ", name)


# ======================= fake servers =======================
def fake_jpeg(progressive):
    sof = b"\xff\xc2" if progressive else b"\xff\xc0"
    return (b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
            + sof + b"\x00\x11\x08\x00\xa0\x00\xa0\x03\x01\x22\x00\x02\x11\x01\x03\x11\x01\xff\xd9")


FAKE_PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)

LOG = []
MA_PLAYERS = {
    "grp": {"player_id": "grp", "display_name": "Whole house", "type": "group", "playback_state": "idle",
            "volume_level": None, "group_childs": ["c1", "c2", "c3"]},
    "c1": {"player_id": "c1", "volume_level": 40}, "c2": {"player_id": "c2", "volume_level": 61},
    "c3": {"player_id": "c3", "volume_level": None},
    "kit": {"player_id": "kit", "display_name": "Kitchen", "playback_state": "playing", "volume_level": 74,
            "current_media": {"title": "AirPlay song", "artist": "Band", "album": "LP", "duration": 180,
                              "elapsed_time": 12.5, "image_url": "http://x/y.jpg"}},
    "solo": {"player_id": "solo", "display_name": "Solo", "playback_state": "playing", "volume_level": 35},
    "progp": {"player_id": "progp", "display_name": "Prog", "playback_state": "playing", "volume_level": 20},
    "badp": {"player_id": "badp", "display_name": "Bad", "playback_state": "playing", "volume_level": 20},
    "noimg": {"player_id": "noimg", "display_name": "NoImg", "playback_state": "playing", "volume_level": 20},
}
MA_QUEUE = {"queue_id": "solo", "elapsed_time": 42.5, "current_item": {
    "name": "Song", "duration": 200,
    "media_item": {"artists": [{"name": "A"}, {"name": "B"}], "album": {"name": "Album"}},
    "image": {"path": "x", "provider": "y", "proxy_id": "abc"}}}


def queue_with_image(qid, proxy_id):
    q = json.loads(json.dumps(MA_QUEUE))
    q["queue_id"] = qid
    if proxy_id is None:
        q["current_item"].pop("image")
    else:
        q["current_item"]["image"] = {"path": "x", "provider": "y", "proxy_id": proxy_id}
    return q


QUEUES = {"solo": MA_QUEUE, "progp": queue_with_image("progp", "prog"),
          "badp": queue_with_image("badp", "bad"), "noimg": queue_with_image("noimg", None)}


def iso_ago(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - seconds)) + ".123456+00:00"


def ha_state(eid):
    base = {"entity_id": eid, "last_changed": "x"}
    if eid == "media_player.theater":      # absolute volume + seek, position 100 s as of 10 s ago
        base.update(state="playing", attributes={
            "friendly_name": "Theater", "volume_level": 0.35, "supported_features": 4 | 2 | 1,
            "media_title": "A Movie", "app_name": "Netflix", "media_duration": 600,
            "media_position": 100, "media_position_updated_at": iso_ago(10)})
    elif eid == "media_player.katelyn":    # volume steps only, no seek, no level
        base.update(state="paused", attributes={
            "friendly_name": "Katelyn", "supported_features": 1024 | 1, "media_title": "Show",
            "media_series_title": "Series", "source": "TV"})
    else:
        return None
    return base


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj, chunked=False, status=200):
        data = json.dumps(obj).encode()
        self.send_response(status)
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            for i in range(0, len(data), 40):
                part = data[i:i + 40]
                self.wfile.write(b"%x\r\n" % len(part) + part + b"\r\n")
            self.wfile.write(b"0\r\n\r\n")
        else:
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    def do_GET(self):
        assert self.headers["Authorization"] == "Bearer tok"
        if self.path.startswith("/imageproxy/"):
            proxy_id, _, query = self.path[len("/imageproxy/"):].partition("?")
            LOG.append(("img", self.path, None))
            fmt = query.split("fmt=")[-1]
            data = None
            if proxy_id == "abc":
                data = FAKE_PNG if fmt == "png" else fake_jpeg(False)
            elif proxy_id == "prog":                          # progressive JPEG: only PNG is usable
                data = FAKE_PNG if fmt == "png" else fake_jpeg(True)
            if data is None:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if fmt == "png" else "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if self.path.startswith("/api/states/"):
            st = ha_state(self.path.rsplit("/", 1)[1])
            return self._send(st) if st else self._send({"message": "Entity not found."}, status=404)
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        assert self.headers["Authorization"] == "Bearer tok"
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api":                           # ---- Music Assistant ----
            cmd, args = body["command"], body["args"]
            LOG.append(("ma", cmd, args))
            if cmd == "players/get":
                return self._send(MA_PLAYERS.get(args["player_id"]))
            if cmd == "player_queues/get_active_queue":
                return self._send(QUEUES.get(args["player_id"]), chunked=True)
            if cmd == "boom":
                return self._send({"error": "no"}, status=500)
            return self._send(None)
        if self.path.startswith("/api/services/media_player/"):   # ---- Home Assistant ----
            LOG.append(("ha", self.path.rsplit("/", 1)[1], body))
            return self._send([])
        self.send_response(404)
        self.end_headers()


srv = HTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
PORT = srv.server_address[1]


def calls(kind, name=None):
    return [(c[1], c[2]) for c in LOG if c[0] == kind and (name is None or c[1] == name)]


# ======================= net =======================
res, headers = net.call_json("127.0.0.1", PORT, "POST", "/api", "tok", {"command": "players/get", "args": {"player_id": "solo"}})
assert res["volume_level"] == 35 and "date" in headers
res, _ = net.call_json("127.0.0.1", PORT, "POST", "/api", "tok", {"command": "player_queues/get_active_queue", "args": {"player_id": "solo"}})
assert res["queue_id"] == "solo"                                  # chunked body decoded
for fn, expect in ((lambda: net.call_json("127.0.0.1", PORT, "POST", "/api", "tok", {"command": "boom", "args": {}}), "HTTP 500"),
                   (lambda: net.call_json("127.0.0.1", PORT, "GET", "/api/states/nope", "tok"), "HTTP 404")):
    try:
        fn()
        raise SystemExit("expected NetError")
    except net.NetError as e:
        assert expect in str(e), e
try:
    net.http("127.0.0.1", 1, "GET", "/", "tok", timeout=1)
    raise SystemExit("expected NetError")
except net.NetError as e:
    assert "network" in str(e)
ok("net: plain, chunked, error status, connection refused")

# ======================= Music Assistant =======================
s = ma.summarize(MA_PLAYERS["solo"], MA_QUEUE, 1000)
assert (s["title"], s["artist"], s["album"], s["duration"], s["elapsed"], s["queue_id"], s["volume"]) == \
       ("Song", "A, B", "Album", 200, 42.5, "solo", 35), s
s = ma.summarize(MA_PLAYERS["kit"], None, 0)
assert (s["title"], s["artist"], s["duration"], s["elapsed"]) == ("AirPlay song", "Band", 180, 12.5)
assert ma.summarize({"player_id": "p", "name": "Solo"}, None, 5)["queue_id"] == "p"
assert ma.summarize({"player_id": "p", "available": False}, None, 5)["state"] == "unavailable"
ok("ma.summarize: queue, current_media fallback, no queue")

net.Worker.POLL_MS = 200
c = ma.Client("127.0.0.1", PORT, "tok")
c.start()
c.set_target({"player_id": "grp"})
time.sleep(0.8)
snap = c.snapshot()
assert snap["ok"] and snap["volume"] == 51 and snap["volume_mode"] == "set" and snap["tid"] == "grp", snap
ok("ma client: group with no volume -> average of members (51)")

c.set_target({"player_id": "solo", "volume_cmd": "players/cmd/group_volume"})
assert c.snapshot()["error"] == "Loading..."
time.sleep(0.8)
assert c.snapshot()["title"] == "Song"
LOG.clear()
for v in range(40, 60):
    c.set_volume(v)
c.play_pause()
c.next()
c.previous()
c.seek(77)
time.sleep(1.0)
vol = calls("ma", "players/cmd/group_volume")
assert 1 <= len(vol) <= 3 and vol[-1][1] == {"player_id": "solo", "volume_level": 59}, vol   # override used, coalesced
assert ("player_queues/play_pause", {"queue_id": "solo"}) in calls("ma")
assert ("player_queues/next", {"queue_id": "solo"}) in calls("ma")
assert ("player_queues/previous", {"queue_id": "solo"}) in calls("ma")
assert ("player_queues/seek", {"queue_id": "solo", "position": 77}) in calls("ma")
ok("ma client: commands, volume_cmd override, 20 volume changes -> %d call(s)" % len(vol))
c.stop()

# cover art
assert ma.is_baseline_jpeg(fake_jpeg(False)) and not ma.is_baseline_jpeg(fake_jpeg(True))
assert not ma.is_baseline_jpeg(b"GIF89a....") and not ma.is_baseline_jpeg(b"") and ma.is_png(FAKE_PNG)
ok("ma: baseline JPEG / progressive JPEG / PNG detection")

c = ma.Client("127.0.0.1", PORT, "tok")
c.start()


def wait_art(player_id, want_key, tries=40):
    c.set_target({"player_id": player_id})
    for _ in range(tries):
        if c.art is not None:
            return c.art
        time.sleep(0.05)
    raise SystemExit("no art result for " + player_id)


LOG.clear()
art = wait_art("solo", "abc")
assert art == ("abc", "jpg", fake_jpeg(False)), art
n_img = len(calls("img"))
time.sleep(0.9)                                           # more polls happen: the art is NOT fetched again
assert len(calls("img")) == n_img == 1, calls("img")
assert "size=160" in LOG[[i for i, c_ in enumerate(LOG) if c_[0] == "img"][0]][1]
ok("ma art: baseline JPEG fetched once (not on every poll), size 160")

art = wait_art("progp", "prog")
assert art == ("prog", "png", FAKE_PNG), art              # progressive JPEG rejected, PNG used
ok("ma art: a progressive JPEG is skipped and PNG is used instead")

# the screen can ask for PNG only (when LVGL does not confirm the JPEG)
art = wait_art("solo", "abc")
assert art[1] == "jpg"
LOG.clear()
c.prefer_art("png")
for _ in range(60):
    if c.art is not art and c.art is not None:
        break
    time.sleep(0.05)
assert c.art[1] == "png" and c.art[2] == FAKE_PNG, c.art
paths = [p for k, p, _ in LOG if k == "img"]
assert paths and all("fmt=png" in p for p in paths), paths
ok("ma art: prefer_art('png') refetches the same image as PNG only")
c.prefer_art("jpg")

art = wait_art("badp", "bad")
assert art == ("bad", None, None), art
assert c.art_error and "no usable" in c.art_error, c.art_error
c.set_target({"player_id": "noimg"})                       # a fresh target whose track has no image: nothing to show
for _ in range(40):
    if c.snapshot().get("ok"):
        break
    time.sleep(0.05)
assert c.snapshot()["ok"] and c.art is None
c.set_target({"player_id": "solo"})
assert c.art is None                                       # switching target forgets the old art
c.stop()

# a track WITH art followed by one WITHOUT must hide the old art
w = ma.Client("127.0.0.1", PORT, "tok")
tgt = {"player_id": "solo"}
w._target = tgt
w._fetch_art(tgt, {"ok": True, "image": {"proxy_id": "abc"}})
assert w.art[1] == "jpg"
w._fetch_art(tgt, {"ok": True, "image": None})
assert w.art == (None, None, None), w.art
ok("ma art: image proxy 404 -> no art; art then no art -> hidden; target switch resets")

# ======================= Home Assistant =======================
for y, mo, d, h, mi, sec in ((2026, 11, 29, 18, 2, 13), (2000, 1, 1, 0, 0, 0), (2024, 2, 29, 23, 59, 59), (1999, 12, 31, 0, 0, 1)):
    assert ha._epoch(y, mo, d, h, mi, sec) == calendar.timegm((y, mo, d, h, mi, sec)), (y, mo, d)
assert ha.parse_iso("2026-11-29T18:02:11.123456+00:00") == calendar.timegm((2026, 11, 29, 18, 2, 11))
assert ha.parse_http_date("Sun, 29 Nov 2026 18:02:13 GMT") == calendar.timegm((2026, 11, 29, 18, 2, 13))
assert ha.parse_iso(None) is None and ha.parse_http_date("garbage") is None
ok("ha: date parsing matches calendar.timegm")

st = ha.summarize(ha_state("media_player.theater"), 0, server_epoch=time.time())
assert st["volume"] == 35 and st["volume_mode"] == "set" and st["can_seek"] is True and st["title"] == "A Movie"
assert st["artist"] == "Netflix" and 108 <= st["elapsed"] <= 112, st["elapsed"]      # 100 s + ~10 s since the update
st = ha.summarize(ha_state("media_player.katelyn"), 0, server_epoch=time.time())
assert st["volume"] is None and st["volume_mode"] == "step" and st["can_seek"] is False
assert st["artist"] == "Series" and st["state"] == "paused"
assert ha.summarize({"state": "off", "attributes": {}}, 0)["volume_mode"] == "none"
ok("ha.summarize: set vs step vs none, seek support, artist fallbacks, position age")

h = ha.Client("127.0.0.1", PORT, "tok")
h.start()
h.set_target({"entity_id": "media_player.theater"})
time.sleep(0.8)
snap = h.snapshot()
assert snap["ok"] and snap["tid"] == "media_player.theater" and snap["volume"] == 35 and 108 <= snap["elapsed"] <= 112, snap
LOG.clear()
h.set_volume(42)
h.play_pause()
h.next()
h.previous()
h.seek(300)
time.sleep(0.8)
assert ("volume_set", {"entity_id": "media_player.theater", "volume_level": 0.42}) in calls("ha")
for svc in ("media_play_pause", "media_next_track", "media_previous_track"):
    assert (svc, {"entity_id": "media_player.theater"}) in calls("ha"), svc
assert ("media_seek", {"entity_id": "media_player.theater", "seek_position": 300}) in calls("ha")
ok("ha client: poll + volume_set (0.42), play/pause, next, previous, seek")

h.set_target({"entity_id": "media_player.katelyn"})
time.sleep(0.6)
assert h.snapshot()["volume_mode"] == "step"
LOG.clear()
h.volume_step(3)
h.volume_step(-1)         # net +2
time.sleep(1.0)
ups = len(calls("ha", "volume_up"))
downs = len(calls("ha", "volume_down"))
assert ups - downs == 2 and ups + downs <= 4, (ups, downs)
h.set_target({"entity_id": "media_player.nope"})
time.sleep(0.6)
assert h.snapshot()["ok"] is False and "404" in h.snapshot()["error"], h.snapshot()
h.stop()
ok("ha client: step mode (net +2 volume steps), unknown entity -> error shown")

# ======================= secrets + YAML =======================
creds._cache = {"ma_token": "secret123"}
r = creds.resolve({"server": {"token": "$ma_token", "host": "h"}, "l": ["$ma_token", "x"], "n": 5, "m": "$nope"})
assert r == {"server": {"token": "secret123", "host": "h"}, "l": ["secret123", "x"], "n": 5, "m": ""}, r
ok("creds.resolve")

cfg_text = open(os.path.join(ROOT, "board", "config.example.yml")).read()
cfg = miniyaml.loads(cfg_text)
assert [a["name"] for a in cfg["areas"]] == ["Living room", "Bedroom", "PC (USB)", "Tesla"]
tv = cfg["areas"][0]["apps"][1]
assert tv["cfg"]["backend"] == "home_assistant" and tv["cfg"]["server"]["port"] == 8123
assert [t["name"] for t in tv["cfg"]["targets"]] == ["Theater", "Katelyn"]
try:
    import yaml
    assert yaml.safe_load(cfg_text) == cfg
    ok("miniyaml: config.example.yml identical to PyYAML")
except ImportError:
    ok("miniyaml: config.example.yml parsed (PyYAML not installed, comparison skipped)")
try:
    miniyaml.loads("label: Music\napp: media\nlabel: TV\n")
    raise SystemExit("duplicate key not rejected")
except miniyaml.YamlError as e:
    assert "line 3" in str(e) and "duplicate key 'label'" in str(e)
ok("miniyaml: a repeated key is rejected with its line number")

# ======================= wifi (fake radio) =======================
network = types.ModuleType("network")
network.STA_IF = 0
network.STAT_WRONG_PASSWORD, network.STAT_NO_AP_FOUND, network.STAT_ASSOC_FAIL = 202, 201, 203
network.STAT_CONNECTING, network.STAT_GOT_IP = 1001, 1010


class FakeWLAN:
    """A radio that follows a script: ssid -> (status codes it reports, polls until it connects or None)."""

    def __init__(self, scan, script, up=False):
        self.scan_result, self.script, self.up = scan, script, up
        self.connect_calls = []
        self.cur = None
        self.polls = 0

    def active(self, flag=None):
        return True

    def scan(self):
        return [(s.encode(), b"", 1, rssi, 3, False) for s, rssi in self.scan_result]

    def connect(self, ssid, password):
        self.connect_calls.append(ssid)
        self.cur, self.polls, self.up = ssid, 0, False

    def disconnect(self):
        self.up = False

    def isconnected(self):
        if self.cur and not self.up:
            codes, connect_at = self.script[self.cur]
            if connect_at is not None and self.polls >= connect_at:
                self.up = True
        return self.up

    def status(self):
        self.polls += 1
        codes, _ = self.script.get(self.cur, ([network.STAT_CONNECTING], None))
        return codes[min(self.polls - 1, len(codes) - 1)]

    def ifconfig(self):
        return ("192.168.1.155", "255.255.255.0", "192.168.1.254", "192.168.1.254")


sys.modules["network"] = network
import wifi  # noqa: E402
wifi.PRE_SCAN_MS = 0
wifi.CONNECT_TIMEOUT_MS = 400


def drive(wlan, nets):
    network.WLAN = lambda i: wlan
    said = []
    conn = wifi.Connector(nets, said.append)
    conn.start()
    for _ in range(400):
        conn.step()
        if conn.done:
            break
        time.sleep(0.005)
    return conn, said


NETS = [{"ssid": "Home", "password": "pw"}, {"ssid": "Phone", "password": "pw2"}]

# a transient failure status must not end the attempt (the bug seen on the real board)
w = FakeWLAN([("Home", -50)], {"Home": ([network.STAT_NO_AP_FOUND, network.STAT_NO_AP_FOUND, network.STAT_CONNECTING], 6)})
conn, said = drive(w, NETS)
assert conn.ok and conn.ssid == "Home" and conn.ip == "192.168.1.155" and w.connect_calls == ["Home"], (conn.ok, said)
ok("wifi: a transient 'AP not found' status is waited out, then it connects")

# already connected (e.g. after a restart): keep it, never disconnect or reconnect
w = FakeWLAN([("Home", -50), ("Other", -40)], {}, up=True)
conn, said = drive(w, NETS)
assert conn.ok and conn.ssid == "Home" and w.connect_calls == [] and w.up, (conn.ok, w.connect_calls)
ok("wifi: already connected -> kept as is, no reconnect")

# what the real board did: it reported 202 ("wrong password") while retrying, then connected
w = FakeWLAN([("Home", -50)], {"Home": ([network.STAT_WRONG_PASSWORD, network.STAT_WRONG_PASSWORD, network.STAT_CONNECTING], 6)})
conn, said = drive(w, NETS)
assert conn.ok and conn.ssid == "Home" and w.connect_calls == ["Home"], (conn.ok, said)
ok("wifi: a transient 202 'wrong password' status is waited out, then it connects")

# a network that really never works: timeout, then the next known network is tried
w = FakeWLAN([("Home", -40), ("Phone", -70)], {"Home": ([network.STAT_WRONG_PASSWORD], None),
                                                "Phone": ([network.STAT_CONNECTING], 2)})
conn, said = drive(w, NETS)
assert conn.ok and conn.ssid == "Phone" and w.connect_calls == ["Home", "Phone"], (said, w.connect_calls)
ok("wifi: a network that never connects times out, next known network is tried")

# the only network keeps failing with 202: say so
w = FakeWLAN([("Home", -50)], {"Home": ([network.STAT_WRONG_PASSWORD], None)})
conn, said = drive(w, NETS)
assert not conn.ok and said[-1] == "Wrong password? Home", said
ok("wifi: persistent 202 on the only network -> 'Wrong password? Home'")

# the first attempt starts from idle: no disconnect() before connect()
class CountingWLAN(FakeWLAN):
    def disconnect(self):
        self.disconnects = getattr(self, "disconnects", 0) + 1
        super().disconnect()
w = CountingWLAN([("Home", -50)], {"Home": ([network.STAT_CONNECTING], 2)})
conn, said = drive(w, NETS)
assert conn.ok and getattr(w, "disconnects", 0) == 0
ok("wifi: first attempt does not disconnect first")

# never connects -> gives up after the timeout, says which network
w = FakeWLAN([("Home", -50)], {"Home": ([network.STAT_NO_AP_FOUND], None)})
conn, said = drive(w, NETS)
assert not conn.ok and said[-1] == "Could not connect to Home", said
ok("wifi: timeout -> 'Could not connect to Home'")

# no known network in range
w = FakeWLAN([("Stranger", -30)], {})
conn, said = drive(w, NETS)
assert not conn.ok and said[-1] == "No known network in range" and w.connect_calls == []
ok("wifi: nothing known in range")

# load_networks
import tempfile  # noqa: E402
with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
    json.dump({"wifi": [{"ssid": "A", "password": "x"}, {"ssid": ""}], "ma_token": "t"}, f)
nets, err = wifi.load_networks(f.name)
assert nets == [{"ssid": "A", "password": "x"}] and err is None
assert wifi.load_networks("/nonexistent/secrets.json")[1] == "No /secrets.json on the board"
ok("wifi.load_networks")
del sys.modules["network"]          # the media tests must not see the fake radio

# ======================= media app (lvgl stubbed) =======================
class Obj:
    def __init__(self, *a, **k):
        self.text = None
        self.value = 0
        self.cbs = []

    def set_text(self, t):
        self.text = t

    def get_value(self):
        return self.value

    def set_value(self, v, *a):
        self.value = v

    def add_event_cb(self, cb, ev, ud):
        self.cbs.append((ev, cb))

    def set_rotation(self, v):
        self.rotation = v

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


class Enum:
    def __getattr__(self, name):
        return name


class Img(Obj):
    mode = "ok"           # "ok": any descriptor works | "raw_only": only one with a header | "never"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.src = None
        self.opa = None
        self.set_src_calls = 0

    def set_src(self, s):
        if Img.mode == "raises":
            raise ValueError("bad descriptor")
        self.src = s
        self.set_src_calls += 1

    def get_src_width(self):
        if Img.mode == "never":
            return 0
        if Img.mode == "raw_only":
            return 160 if (self.src or {}).get("header") else 0
        return 160

    def set_style_opa(self, v, sel):
        self.opa = v


lv = types.ModuleType("lvgl")
lv.obj = lv.label = lv.arc = Obj
lv.image = Img
lv.image_dsc_t = lambda d: d
lv.COLOR_FORMAT = Enum()
lv.SYMBOL = Enum()
lv.RADIUS_CIRCLE = 0x7FFF
lv.IMAGE_HEADER_MAGIC = 0x19
INIT_CALLS = []
lv.tjpgd_init = lambda: INIT_CALLS.append('tjpgd')
lv.lodepng_init = lambda: INIT_CALLS.append('lodepng')
lv.color_hex = lambda x: x
lv.ALIGN = lv.PART = lv.EVENT = Enum()
sys.modules["lvgl"] = lv
import media  # noqa: E402


class FakeHw:
    def __init__(self, net_ok=True):
        self.root = Obj()
        self.net = {"ok": net_ok, "ssid": "x", "ip": "1.2.3.4"}
        self.knob_handler = None
        self.ticks = []

    def set_knob_handler(self, fn):
        self.knob_handler = fn

    def add_tick(self, fn):
        if fn not in self.ticks:
            self.ticks.append(fn)

    def remove_tick(self, fn):
        if fn in self.ticks:
            self.ticks.remove(fn)

    def tick(self):
        for fn in list(self.ticks):
            fn()


class FakeClient:
    def __init__(self, host, port, token):
        self.args = (host, port, token)
        self.snap = {"ok": False, "error": "Connecting..."}
        self.calls = []
        self.art = None              # like net.Worker: (key, kind, bytes) once fetched
        self.art_error = None
        self.started = self.stopped = False

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def snapshot(self):
        return self.snap

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a: self.calls.append((name,) + a)


def texts():
    return {k: media.S[k].text for k in ("title", "artist", "time", "mode", "pill")}


def push(client, **snap):
    snap.setdefault("ok", True)
    snap.setdefault("at", time.ticks_ms())
    client.snap = snap


MA_CFG = {"backend": "music_assistant", "server": {"host": "h", "token": "t"},
          "targets": [{"name": "Living room", "player_id": "p1"}, {"name": "Whole house", "player_id": "g1"}]}
HA_CFG = {"backend": "home_assistant", "server": {"host": "h", "port": 8123, "token": "t"},
          "targets": [{"name": "Theater", "entity_id": "media_player.theater"},
                      {"name": "Katelyn", "entity_id": "media_player.katelyn"}]}

# problems are shown, nothing starts
for cfg, hw_ok, expect in (
        ({"server": {"host": "h"}, "targets": MA_CFG["targets"]}, True, "Set server host/token"),
        ({"server": MA_CFG["server"], "targets": []}, True, "No targets set"),
        ({"backend": "home_assistant", "server": MA_CFG["server"], "targets": [{"name": "x", "player_id": "p"}]}, True, "Target needs entity_id"),
        ({"backend": "nope", "server": MA_CFG["server"], "targets": MA_CFG["targets"]}, True, "Unknown backend"),
        (MA_CFG, False, "Needs Wi-Fi")):
    hw = FakeHw(hw_ok)
    media.start(hw, cfg)
    assert not hw.ticks and hw.knob_handler is None
    media.stop(hw)                      # must be safe after a failed start
ok("media: config problems are reported, start/stop stay safe")

# --- Music Assistant, absolute volume ---
ma.Client = FakeClient
hw = FakeHw()
media.start(hw, MA_CFG)
cl = media.S["client"]
assert cl.started and cl.args == ("h", 8095, "t") and hw.knob_handler and hw.ticks
assert cl.calls[0] == ("set_target", MA_CFG["targets"][0]) and texts()["pill"] == "LIVING ROOM"
push(cl, title="Song", artist="Artist", album="Album", duration=200, elapsed=50, state="playing",
     volume=30, volume_mode="set", can_seek=True)
hw.tick()
t = texts()
assert (t["title"], t["artist"], t["mode"]) == ("Song", "Artist", "VOL 30%") and media.S["playing"] is True, t
assert media.S["ring"].value == 30 and t["time"].startswith("0:5") and t["time"].endswith("/ 3:20"), t
hw.knob_handler(3)                                  # +3 clicks * volume_step 2
assert media.S["vol"] == 36 and ("set_volume", 36) in cl.calls and media.S["ring"].value == 36
hw.knob_handler(-1)
assert media.S["vol"] == 34
push(cl, title="Song", artist="Artist", duration=200, elapsed=50, state="playing", volume=10, volume_mode="set", can_seek=True)
hw.tick()
assert media.S["vol"] == 34, "a poll right after turning the knob must not snap the ring back"
media.S["vol_user_ms"] = time.ticks_add(time.ticks_ms(), -5000)
push(cl, title="Song", artist="Artist", duration=200, elapsed=50, state="playing", volume=10, volume_mode="set", can_seek=True)
hw.tick()
assert media.S["vol"] == 10 and media.S["ring"].value == 10        # later it follows the server again
def drag_ring(value):
    for cb_ev, cb in media.S["ring"].cbs:
        if cb_ev == "VALUE_CHANGED":
            media.S["ring"].value = value
            cb(None)

drag_ring(77)
assert ("set_volume", 77) not in cl.calls and media.S["ring"].value == media.S["vol"], \
    "a touch on the ring must not change the volume by default"
ok("media/MA: now playing, ring follows server, knob volume, poll doesn't fight the knob, ring taps ignored")

# ring_touch: true -> dragging the ring sets the volume
hw2 = FakeHw()
media.start(hw2, dict(MA_CFG, ring_touch=True))
cl2 = media.S["client"]
drag_ring(64)
assert ("set_volume", 64) in cl2.calls
media.stop(hw2)
ok("media/MA: ring_touch: true lets a drag set the volume")
hw, cl = hw, cl          # the earlier instance's S was replaced by hw2's; restart it for the next checks
media.start(hw, MA_CFG)
cl = media.S["client"]
push(cl, title="Song", artist="Artist", duration=200, elapsed=50, state="playing", volume=30, volume_mode="set", can_seek=True)
hw.tick()
assert hw.knob_handler is not None

# an exception inside a callback is printed, not raised into LVGL
boom = media._safe(lambda: 1 / 0)
boom()
ok("media: _safe swallows an exception raised inside a callback")

# seek mode
media._toggle_mode(None)
assert texts()["mode"] == "SEEK +5s"
hw.knob_handler(2)
assert media.S["seek_to"] == int(media.S["elapsed_now"]) + 10 or media.S["seek_to"] > 0
before = len([c for c in cl.calls if c[0] == "seek"])
media.S["seek_at"] = time.ticks_add(time.ticks_ms(), -500)
hw.tick()
assert len([c for c in cl.calls if c[0] == "seek"]) == before + 1 and media.S["seek_to"] is None
media._toggle_mode(None)
ok("media/MA: seek mode debounces and sends one seek")

# cycling targets, transport
media._cycle(None)
assert cl.calls[-1] == ("set_target", MA_CFG["targets"][1]) and texts()["pill"] == "WHOLE HOUSE"
media.stop(hw)
assert cl.stopped and not hw.ticks and hw.knob_handler is None
ok("media/MA: cycle targets, stop")


# ---- tape-deck keys and reels ----
def fire(obj, event):
    hit = [cb for ev, cb in obj.cbs if ev == event]
    assert hit, "no %s callback on that key (has %s)" % (event, [ev for ev, _ in obj.cbs])
    hit[0](None)


hw = FakeHw()
media.start(hw, dict(MA_CFG, skip_seconds=10))
cl = media.S["client"]
push(cl, title="Song", artist="A", duration=200, elapsed=100, state="playing", volume=30, volume_mode="set", can_seek=True)
hw.tick()
assert media.S["playing"] is True and media.S["play_lbl"].text == "PAUSE"        # shows the pause glyph while playing
push(cl, title="Song", artist="A", duration=200, elapsed=100, state="paused", volume=30, volume_mode="set", can_seek=True)
hw.tick()
assert media.S["playing"] is False and media.S["play_lbl"].text == "PLAY"
fire(media.S["play_key"], "SHORT_CLICKED")
assert cl.calls[-1] == ("play_pause",)

# << and >> tap: seek by skip_seconds; taps add up; one debounced seek is sent
base = media.S["elapsed_now"]
fire(media.S["rew_key"], "SHORT_CLICKED")
assert abs(media.S["seek_to"] - (base - 10)) <= 1, (media.S["seek_to"], base)
fire(media.S["ff_key"], "SHORT_CLICKED")
fire(media.S["ff_key"], "SHORT_CLICKED")
assert abs(media.S["seek_to"] - (base + 10)) <= 1
n = len([c for c in cl.calls if c[0] == "seek"])
media.S["seek_at"] = time.ticks_add(time.ticks_ms(), -500)
hw.tick()
seeks = [c for c in cl.calls if c[0] == "seek"]
assert len(seeks) == n + 1 and abs(seeks[-1][1] - (base + 10)) <= 1, seeks
# hold: change track
fire(media.S["rew_key"], "LONG_PRESSED")
assert cl.calls[-1] == ("previous",)
fire(media.S["ff_key"], "LONG_PRESSED")
assert cl.calls[-1] == ("next",)
# a seek never goes below 0 or past the end
media.S["seek_to"] = None
media.S["elapsed_now"] = 3
fire(media.S["rew_key"], "SHORT_CLICKED")
assert media.S["seek_to"] == 0
media.S["seek_to"] = None
media.S["elapsed_now"] = 195
fire(media.S["ff_key"], "SHORT_CLICKED")
assert media.S["seek_to"] == 199
media.stop(hw)
ok("media keys: play/pause glyph, << >> seek with debounce and clamping, hold = previous/next")

hw = FakeHw()
media.start(hw, MA_CFG)                                    # the rule does not depend on the backend
cl = media.S["client"]
push(cl, title="Movie", artist="Netflix", duration=600, elapsed=100, state="playing", volume=None, volume_mode="step", can_seek=False)
hw.tick()
fire(media.S["rew_key"], "SHORT_CLICKED")
assert cl.calls[-1] == ("previous",)
fire(media.S["ff_key"], "SHORT_CLICKED")
assert cl.calls[-1] == ("next",) and not [c for c in cl.calls if c[0] == "seek"]
media.stop(hw)
ok("media keys: on a player that cannot seek, << and >> change track")

hw = FakeHw()
media.start(hw, dict(MA_CFG, skip_seconds=30))
cl = media.S["client"]
push(cl, title="Song", artist="A", duration=500, elapsed=100, state="playing", volume=30, volume_mode="set", can_seek=True)
hw.tick()
base = media.S["elapsed_now"]
fire(media.S["ff_key"], "SHORT_CLICKED")
assert abs(media.S["seek_to"] - (base + 30)) <= 1
media.stop(hw)
ok("media keys: skip_seconds from the config")

# reels turn while playing and stop when paused
hw = FakeHw()
media.start(hw, MA_CFG)
cl = media.S["client"]
spokes = media.S["spokes"]
assert len(spokes) == 6
push(cl, title="Song", artist="A", duration=200, elapsed=10, state="playing", volume=30, volume_mode="set", can_seek=True)
hw.tick()                                                  # playing starts: the reels already turn once
before = [a.rotation for a, b in spokes]
assert before != [b for a, b in spokes]
media.S["spin_at"] = time.ticks_add(time.ticks_ms(), -500)
hw.tick()
assert [a.rotation for a, b in spokes] == [(r + media.SPIN_DEG) % 360 for r in before]
not_due = [a.rotation for a, b in spokes]
hw.tick()                                                  # less than SPIN_MS later: no step yet
assert [a.rotation for a, b in spokes] == not_due
push(cl, title="Song", artist="A", duration=200, elapsed=10, state="paused", volume=30, volume_mode="set", can_seek=True)
hw.tick()
frozen = [a.rotation for a, b in spokes]
media.S["spin_at"] = time.ticks_add(time.ticks_ms(), -500)
hw.tick()
assert [a.rotation for a, b in spokes] == frozen
media.stop(hw)
ok("media reels: spin while playing, stop when paused")

# --- cover art on screen ---
hw = FakeHw()
media.start(hw, MA_CFG)
cl = media.S["client"]
img = media.S["art_img"]
assert img.opa == 0                                        # hidden until there is art
cl.art = ("k1", "jpg", b"\xff\xd8data")
hw.tick()
assert img.src["data"] == b"\xff\xd8data" and img.src["data_size"] == len(b"\xff\xd8data") and img.opa == 255 and img.set_src_calls == 1
hw.tick()
assert img.set_src_calls == 1                              # the same art is not decoded again
Img.mode = "raw_only"                                      # first descriptor form is rejected, second accepted
cl.art = ("k2", "png", b"\x89PNGdata")
hw.tick()
assert "header" in media.S["art_dsc"] and img.opa == 255 and img.set_src_calls == 3
Img.mode = "never"                                         # LVGL reports width 0 for a JPEG
cl.art = ("k3", "jpg", b"junk")
hw.tick()
assert img.opa == 0 and ("prefer_art", "png") in cl.calls and media.S["art_note"].text == "trying PNG"
cl.art = ("k3b", "png", b"\x89PNGdata")                   # the PNG is also unconfirmed: show it anyway
hw.tick()
assert img.opa == 255 and media.S["art_note"].text == "art unverified"
Img.mode = "raises"                                        # LVGL rejects it outright
cl.art = ("k3c", "png", b"\x89PNGdata2")
hw.tick()
assert img.opa == 0 and media.S["art_note"].text == "decode failed"
Img.mode = "ok"
cl.art = ("k5", "jpg", b"\xff\xd8more")
hw.tick()
assert img.opa == 255 and media.S["art_note"].text == ""
cl.art_error = "HTTP 404"
cl.art = ("k6", None, None)                                # server had no art: say why in the box
hw.tick()
assert media.S["art_note"].text == "HTTP 404" and img.opa == 0
media._cycle(None)                                         # new target: the old art is hidden at once
assert img.opa == 0
media.stop(hw)
ok("media art: shown once, 2nd descriptor form as fallback, undecodable art hidden, hidden on target switch")

# the compiled-in decoders are registered once, only when a decode did not work
hw = FakeHw()
lv._knob_decoders = False
del INIT_CALLS[:]
media.start(hw, MA_CFG)
cl = media.S["client"]
Img.mode = "ok"
cl.art = ("d1", "jpg", b"\xff\xd8fine")
hw.tick()
assert INIT_CALLS == [] and media.S["art_img"].opa == 255          # a working decode never calls them
Img.mode = "never"
cl.art = ("d2", "jpg", b"junk")
hw.tick()
assert INIT_CALLS == ["tjpgd", "lodepng"], INIT_CALLS
cl.art = ("d3", "png", b"\x89PNGjunk")
hw.tick()
assert INIT_CALLS == ["tjpgd", "lodepng"], "decoders must be registered only once"
Img.mode = "ok"
media.stop(hw)
ok("media art: compiled-in decoders are registered once, and only after a failed decode")

# --- an offline device says so and ignores the knob ---
hw = FakeHw()
media.start(hw, MA_CFG)
cl = media.S["client"]
push(cl, state="unavailable", player_name="Kitchen", volume=None, volume_mode="set", can_seek=True)
hw.tick()
assert texts()["title"] == "UNAVAILABLE" and texts()["artist"] == "Kitchen"
n = len(cl.calls)
hw.knob_handler(2)
assert len(cl.calls) == n
push(cl, title="Song", artist="A", state="playing", volume=30, volume_mode="set", can_seek=True)
hw.tick()
assert texts()["title"] == "Song"
hw.knob_handler(1)
assert len(cl.calls) > n                                   # back online: the knob works again
media.stop(hw)
ok("media: an unavailable device shows 'Unavailable' and ignores the knob until it is back")

# --- Home Assistant, step-only TV ---
import ha as ha_mod  # noqa: E402
ha_mod.Client = FakeClient
hw = FakeHw()
media.start(hw, HA_CFG)
cl = media.S["client"]
assert cl.args == ("h", 8123, "t") and cl.calls[0] == ("set_target", HA_CFG["targets"][0])
push(cl, title="Movie", artist="Netflix", duration=600, elapsed=100, state="paused", volume=None,
     volume_mode="step", can_seek=False)
hw.tick()
assert texts()["mode"] == "VOL STEPS" and media.S["playing"] is False and media.S["ring"].value == 0
hw.knob_handler(2)
assert ("volume_step", 2) in cl.calls and not [c for c in cl.calls if c[0] == "set_volume"]
media._toggle_mode(None)
assert texts()["mode"] == "NO SEEK"
n = len(cl.calls)
hw.knob_handler(1)
assert len(cl.calls) == n                       # no seek attempted on a player that can't
media._toggle_mode(None)
push(cl, title="Movie", artist="Netflix", duration=600, elapsed=100, state="playing", volume=None,
     volume_mode="none", can_seek=False)
hw.tick()
n = len(cl.calls)
hw.knob_handler(1)
assert texts()["mode"] == "NO VOL" and len(cl.calls) == n
media.stop(hw)
ok("media/HA: step-only TV (steps, empty ring, no seek), player with no volume control")

print("\n%d checks passed" % len(PASSED))
