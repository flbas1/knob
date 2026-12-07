#!/usr/bin/env python3
"""Probe a Music Assistant server (run on your computer, not on the knob).

The token is read from the environment and never printed.

    export MA_URL=http://192.168.1.20:8095
    export MA_TOKEN=...your token...

    python3 tools/ma_probe.py                       list players/groups + active queues (read-only)
    python3 tools/ma_probe.py --check PLAYER_ID     show exactly what the knob would display for it
    python3 tools/ma_probe.py --image PLAYER_ID     test cover-art URLs: status, size, JPEG type
    python3 tools/ma_probe.py --test-volume PLAYER_ID        resend the CURRENT volume (changes nothing)
    python3 tools/ma_probe.py --test-group-volume GROUP_ID   same, via the group command

The --test-* flags refuse to run when the player reports no volume.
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


def jpeg_info(data):
    if data[:2] != b"\xff\xd8":
        return "NOT a JPEG (starts %r)" % data[:8]
    i = 2
    while i + 9 < len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h = int.from_bytes(data[i + 5:i + 7], "big")
            w = int.from_bytes(data[i + 7:i + 9], "big")
            if marker == 0xC2:
                return "JPEG %dx%d PROGRESSIVE (LVGL's TJpgDec cannot decode this)" % (w, h)
            return "JPEG %dx%d baseline (TJpgDec can decode this)" % (w, h)
        if marker == 0xD8 or marker == 0x01 or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return "JPEG (no frame header found)"


def fetch(url, token=None):
    req = urllib.request.Request(url)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, None, e.read()[:120]
    except urllib.error.URLError as e:
        return 0, None, str(e.reason).encode()


def image_of(player, queue):
    qi = (queue or {}).get("current_item") or {}
    mi = qi.get("media_item") or {}
    img = qi.get("image") or mi.get("image")
    if not img:
        cm = player.get("current_media") or {}
        if cm.get("image_url"):
            img = {"path": cm["image_url"], "remotely_accessible": True}
    return img


def queue_for(pid):
    try:
        return call("player_queues/get_active_queue", {"player_id": pid})
    except SystemExit as e:
        print("  (no queue: %s)" % e)
        return None


def list_all():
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
        if p.get("current_media"):
            cm = p["current_media"]
            print("    current_media: %s - %s" % (cm.get("artist"), cm.get("title")))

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
        album = mi.get("album")
        print("- %s  (queue_id %s)" % (get(p, "display_name", "name"), q.get("queue_id")))
        print("    now playing: %s | %s | album %s" % (
            item.get("name"), ", ".join(artists), album.get("name") if isinstance(album, dict) else album))
        print("    duration: %s  elapsed: %s  state: %s" % (item.get("duration"), q.get("elapsed_time"), q.get("state")))
        print("    image: %s" % json.dumps(item.get("image") or mi.get("image"))[:300])


def check(pid):
    """Run the same summarize() the knob uses, on real data."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "board"))
    import ma
    player = call("players/get", {"player_id": pid})
    print("players/get ok; keys:", sorted(player.keys())[:30])
    queue = queue_for(pid)
    snap = ma.summarize(player, queue, 0)
    if snap["volume"] is None and player.get("group_childs"):
        vols = []
        for cid in player["group_childs"][:8]:
            child = call("players/get", {"player_id": cid})
            if child.get("volume_level") is not None:
                vols.append(child["volume_level"])
        if vols:
            snap["volume"] = int(sum(vols) / len(vols) + 0.5)
            print("(volume derived from %d group member(s): %s)" % (len(vols), vols))
    print("\nthe knob would show:")
    for k in ("player_name", "state", "volume", "title", "artist", "album", "duration", "elapsed", "queue_id"):
        print("  %-12s %s" % (k, snap.get(k)))
    print("  %-12s %s" % ("image", json.dumps(snap.get("image"))[:200]))


def image(pid):
    player = call("players/get", {"player_id": pid})
    img = image_of(player, queue_for(pid))
    if not img:
        raise SystemExit("nothing playing with an image on %s" % pid)
    print("image object:", json.dumps(img)[:300])
    pid_ = img.get("proxy_id")
    tests = []
    if pid_:
        for size in (160, 256):
            tests.append(("proxy size=%d" % size, "%s/imageproxy/%s?size=%d&fmt=jpg" % (URL, pid_, size)))
    elif img.get("path", "").startswith("http"):
        tests.append(("public URL", img["path"]))
    for name, url in tests:
        for with_token in (False, True):
            status, ctype, body = fetch(url, TOKEN if with_token else None)
            label = "%s %s" % (name, "with token" if with_token else "no token")
            if status == 200:
                fn = "art_%s%s.jpg" % (name.split("=")[-1] if "=" in name else "public", "_tok" if with_token else "")
                open(fn, "wb").write(body)
                print("  %-30s HTTP 200  %s  %d bytes  %s  -> saved %s" % (
                    label, ctype, len(body), jpeg_info(body), fn))
                break
            print("  %-30s HTTP %s  %s" % (label, status, body[:100]))


def test_volume(pid, group):
    cmd = "players/cmd/group_volume" if group else "players/cmd/volume_set"
    player = call("players/get", {"player_id": pid})
    level = player.get("volume_level")
    if level is None:
        raise SystemExit("%s reports no volume_level (groups often don't); refusing to send a volume. "
                         "Try one of its member players instead." % pid)
    print("player %s volume_level=%s; sending %s with the same level" % (pid, level, cmd))
    print("  result:", json.dumps(call(cmd, {"player_id": pid, "volume_level": int(level)}))[:200])


def main():
    if not URL or not TOKEN:
        raise SystemExit("set MA_URL and MA_TOKEN first (see the top of this file)")
    a = sys.argv[1:]
    if not a:
        list_all()
    elif a[0] == "--check" and len(a) > 1:
        check(a[1])
    elif a[0] == "--image" and len(a) > 1:
        image(a[1])
    elif a[0] in ("--test-volume", "--test-group-volume") and len(a) > 1:
        test_volume(a[1], a[0] == "--test-group-volume")
    else:
        raise SystemExit(__doc__)


main()
