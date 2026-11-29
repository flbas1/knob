#!/usr/bin/env python3
"""Probe a Music Assistant server (run on your computer, not on the knob).

Lists players and groups with their ids, volume and state, then shows the active
queue's now-playing item and its image info. Read-only unless you pass a --test-* flag.
The token is read from the environment and never printed.

    export MA_URL=http://192.168.1.20:8095
    export MA_TOKEN=...your token...
    python3 tools/ma_probe.py
    python3 tools/ma_probe.py --test-volume PLAYER_ID          # sets volume to its CURRENT value
    python3 tools/ma_probe.py --test-group-volume GROUP_ID     # same, via the group command
"""
import json
import os
import sys
import urllib.error
import urllib.request

URL = os.environ.get("MA_URL", "").rstrip("/")
TOKEN = os.environ.get("MA_TOKEN", "")


def call(command, args=None):
    req = urllib.request.Request(
        URL + "/api",
        data=json.dumps({"command": command, "args": args or {}}).encode(),
        headers={"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise SystemExit("  ERR %s -> HTTP %d %s" % (command, e.code, e.read()[:200].decode(errors="replace")))
    except urllib.error.URLError as e:
        raise SystemExit("  ERR %s -> %s" % (command, e.reason))


def get(d, *keys):
    for k in keys:
        if isinstance(d, dict) and k in d:
            return d[k]
    return None


def main():
    if not URL or not TOKEN:
        raise SystemExit("set MA_URL and MA_TOKEN first (see the top of this file)")

    args = sys.argv[1:]
    if args[:1] == ["--test-volume"] or args[:1] == ["--test-group-volume"]:
        cmd = "players/cmd/volume_set" if args[0] == "--test-volume" else "players/cmd/group_volume"
        pid = args[1]
        player = call("players/get", {"player_id": pid})
        level = int(player.get("volume_level") or 0)
        print("player %s volume_level=%s; sending %s with the same level" % (pid, level, cmd))
        print("  result:", json.dumps(call(cmd, {"player_id": pid, "volume_level": level}))[:200])
        return

    players = call("players/all")
    if isinstance(players, dict):
        players = players.get("items") or players.get("players") or []
    print("%d players/groups" % len(players))
    for p in players:
        print("- %s" % (get(p, "display_name", "name") or "?"))
        print("    player_id:   %s" % p.get("player_id"))
        print("    type:        %s   available: %s" % (p.get("type"), p.get("available")))
        print("    state:       %s   volume: %s   muted: %s" % (
            get(p, "playback_state", "state"), p.get("volume_level"), p.get("volume_muted")))
        if p.get("group_childs") or p.get("synced_to") or p.get("active_group"):
            print("    group_childs: %s  synced_to: %s  active_group: %s" % (
                p.get("group_childs"), p.get("synced_to"), p.get("active_group")))

    print("\nActive queues:")
    for p in players:
        pid = p.get("player_id")
        try:
            q = call("player_queues/get_active_queue", {"player_id": pid})
        except SystemExit as e:
            print("  %s: %s" % (pid, e))
            continue
        if not q:
            continue
        item = q.get("current_item") or {}
        mi = item.get("media_item") or {}
        artists = [a.get("name") for a in (mi.get("artists") or []) if isinstance(a, dict)]
        print("- %s  (queue_id %s)" % (get(p, "display_name", "name"), q.get("queue_id")))
        print("    now playing: %s | %s | album %s" % (
            item.get("name"), ", ".join(artists), (mi.get("album") or {}).get("name")
            if isinstance(mi.get("album"), dict) else mi.get("album")))
        print("    duration: %s  elapsed: %s  state: %s" % (
            item.get("duration"), q.get("elapsed_time"), q.get("state")))
        print("    image: %s" % json.dumps(item.get("image") or mi.get("image"))[:300])


main()
