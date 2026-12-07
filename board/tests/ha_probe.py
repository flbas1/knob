#!/usr/bin/env python3
"""Probe Home Assistant (run on your computer, not on the knob). Read-only.

Lists the media_player entities with what they support, and shows what the knob would
display for one. The token is read from the environment and never printed.

    export HA_URL=http://192.168.1.200:8123
    export HA_TOKEN=...a long-lived access token (HA profile page)...

    python3 tools/ha_probe.py                              list media_player entities
    python3 tools/ha_probe.py --check media_player.theater   what the knob would show
"""
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
import ha

URL = os.environ.get("HA_URL", "").rstrip("/")
TOKEN = os.environ.get("HA_TOKEN", "")

FEATURES = {1: "PAUSE", 2: "SEEK", 4: "VOLUME_SET", 8: "VOLUME_MUTE", 16: "PREVIOUS_TRACK",
            32: "NEXT_TRACK", 128: "TURN_ON", 256: "TURN_OFF", 512: "PLAY_MEDIA",
            1024: "VOLUME_STEP", 2048: "SELECT_SOURCE", 4096: "STOP"}


def get(path):
    req = urllib.request.Request(URL + path, headers={"Authorization": "Bearer " + TOKEN})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read()), r.headers
    except urllib.error.HTTPError as e:
        raise SystemExit("ERR %s -> HTTP %d %s" % (path, e.code, e.read()[:150].decode(errors="replace")))
    except urllib.error.URLError as e:
        raise SystemExit("ERR %s -> %s" % (path, e.reason))


def features(n):
    return ", ".join(name for bit, name in FEATURES.items() if n & bit) or "(none reported)"


def list_all():
    states, _ = get("/api/states")
    players = [s for s in states if s.get("entity_id", "").startswith("media_player.")]
    print("%d media_player entities" % len(players))
    for s in players:
        a = s.get("attributes") or {}
        snap = ha.summarize(s, 0)
        print("- %s   (%s)" % (s["entity_id"], a.get("friendly_name")))
        print("    state: %s   volume_level: %s   knob volume: %s" % (
            s.get("state"), a.get("volume_level"),
            {"set": "ring (absolute level)", "step": "one step per click",
             "none": "none"}[snap["volume_mode"]]))
        print("    supports: %s" % features(a.get("supported_features") or 0))
        if a.get("media_title") or a.get("app_name"):
            print("    now: %s | %s | app %s" % (a.get("media_title"), a.get("media_artist"), a.get("app_name")))


def check(entity):
    obj, headers = get("/api/states/" + entity)
    snap = ha.summarize(obj, 0, ha.parse_http_date(headers.get("Date")))
    print("the knob would show:")
    for k in ("player_name", "state", "volume", "volume_mode", "can_seek", "title", "artist",
              "album", "duration", "elapsed"):
        print("  %-12s %s" % (k, snap.get(k)))
    print("  %-12s %s" % ("image", str(snap.get("image"))[:100]))
    a = obj.get("attributes") or {}
    print("\nraw attribute names:", sorted(a.keys()))


def main():
    if not URL or not TOKEN:
        raise SystemExit("set HA_URL and HA_TOKEN first (see the top of this file)")
    a = sys.argv[1:]
    if not a:
        list_all()
    elif a[0] == "--check" and len(a) > 1:
        check(a[1])
    else:
        raise SystemExit(__doc__)


main()
