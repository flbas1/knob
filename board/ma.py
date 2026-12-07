"""Music Assistant backend for the media app.

Talks to Music Assistant's HTTP API: POST <host>:<port>/api with
{"command": "...", "args": {...}} and a Bearer token. Targets are players or groups
({"name": ..., "player_id": ..., "volume_cmd": optional override}).

The command names are constants below, in one place, so they are easy to fix. Check them
against your server's API docs at http://<ma-host>:8095/api-docs; tools/ma_probe.py tests
the read commands against your server.
"""
import time
import net
from net import NetError
from net import NetError as MAError          # old name

CMD_PLAYER_GET = "players/get"
CMD_ACTIVE_QUEUE = "player_queues/get_active_queue"
CMD_VOLUME_SET = "players/cmd/volume_set"
CMD_VOLUME_UP = "players/cmd/volume_up"
CMD_VOLUME_DOWN = "players/cmd/volume_down"
CMD_PLAY_PAUSE = "player_queues/play_pause"
CMD_NEXT = "player_queues/next"
CMD_PREVIOUS = "player_queues/previous"
CMD_SEEK = "player_queues/seek"

DEFAULT_PORT = 8095


ART_SIZE = 160       # Music Assistant's image proxy only serves fixed sizes: 80, 160, 256, 512, 1024


def is_png(data):
    return data[:8] == b"\x89PNG\r\n\x1a\n"


def is_baseline_jpeg(data):
    """LVGL's JPEG decoder (TJpgDec) reads baseline JPEGs only, not progressive ones."""
    if data[:2] != b"\xff\xd8":
        return False
    i = 2
    n = len(data)
    while i + 9 < n:
        if data[i] != 0xFF:
            i += 1
            continue
        m = data[i + 1]
        if m == 0xC0 or m == 0xC1:
            return True
        if m == 0xC2:
            return False
        if m == 0xD8 or m == 0x01 or m == 0xFF or 0xD0 <= m <= 0xD7:
            i += 1 if m == 0xFF else 2
            continue
        i += 2 + ((data[i + 2] << 8) | data[i + 3])
    return False


def request(host, port, token, command, args=None):
    """One API call. Returns the decoded JSON result; raises NetError."""
    result, _ = net.call_json(host, port, "POST", "/api", token,
                              {"command": command, "args": args or {}})
    return result


def summarize(player, queue, now):
    """Turn the raw player + queue JSON into the flat dict the UI uses."""
    queue = queue or {}
    snap = {"ok": True, "at": now}
    snap["player_name"] = player.get("display_name") or player.get("name")
    snap["state"] = player.get("playback_state") or player.get("state")
    if player.get("available") is False:
        snap["state"] = "unavailable"
    snap["volume"] = player.get("volume_level")
    snap["muted"] = player.get("volume_muted")
    qi = queue.get("current_item") or {}
    mi = qi.get("media_item") or {}
    snap["queue_id"] = queue.get("queue_id") or player.get("player_id")
    snap["title"] = qi.get("name") or mi.get("name")
    artists = mi.get("artists") or []
    names = [a.get("name") for a in artists if isinstance(a, dict) and a.get("name")]
    snap["artist"] = ", ".join(names) or mi.get("artist") or ""
    album = mi.get("album")
    snap["album"] = album.get("name") if isinstance(album, dict) else (album or "")
    snap["duration"] = qi.get("duration") or mi.get("duration")
    snap["elapsed"] = queue.get("elapsed_time")
    snap["image"] = qi.get("image") or mi.get("image")      # used later for cover art
    # Players playing from outside MA's queue (AirPlay etc.) describe themselves here
    cm = player.get("current_media") or {}
    if not snap["title"] and cm:
        snap["title"] = cm.get("title")
        snap["artist"] = snap["artist"] or cm.get("artist") or ""
        snap["album"] = snap["album"] or cm.get("album") or ""
        snap["duration"] = snap["duration"] or cm.get("duration")
        if snap["elapsed"] is None:
            snap["elapsed"] = cm.get("elapsed_time")
        if not snap["image"] and cm.get("image_url"):
            snap["image"] = {"path": cm.get("image_url"), "remotely_accessible": True}
    return snap


class Client(net.Worker):
    def __init__(self, host, port, token):
        super().__init__()
        self.host = host
        self.port = port
        self.token = token
        self._qid = None
        self._art_prefer = "jpg"

    def target_id(self, target):
        return target["player_id"]

    def set_target(self, target):
        self._qid = None
        super().set_target(target)

    def _call(self, name, args):
        return request(self.host, self.port, self.token, name, args)

    def _children_volume(self, player):
        """Groups often report no volume: use the average of their members instead."""
        total = 0
        count = 0
        for cid in (player.get("group_childs") or [])[:8]:
            try:
                child = self._call(CMD_PLAYER_GET, {"player_id": cid})
            except NetError:
                continue
            v = child.get("volume_level") if isinstance(child, dict) else None
            if v is not None:
                total += v
                count += 1
        return int(total / count + 0.5) if count else None

    def poll(self, target):
        pid = target["player_id"]
        player = self._call(CMD_PLAYER_GET, {"player_id": pid})
        if not isinstance(player, dict):
            raise NetError("player not found")
        try:
            queue = self._call(CMD_ACTIVE_QUEUE, {"player_id": pid})
        except NetError:
            queue = None                # a player with no queue yet is fine
        snap = summarize(player, queue, time.ticks_ms())
        if snap["volume"] is None:
            snap["volume"] = self._children_volume(player)
        snap["volume_mode"] = "set"
        snap["can_seek"] = True
        self._qid = snap["queue_id"]
        return snap

    def art_key(self, snap):
        img = snap.get("image")
        return img.get("proxy_id") if isinstance(img, dict) else None

    def prefer_art(self, fmt):
        self._art_prefer = fmt
        self._art_key = None            # fetch the current image again on the next poll

    def fetch_art(self, target, snap):
        """JPEG first (small), then PNG; or PNG only once the screen asked for it."""
        proxy_id = snap["image"]["proxy_id"]
        if self._art_prefer == "png":
            formats = (("png", is_png),)
        else:
            formats = (("jpg", is_baseline_jpeg), ("jpeg", is_baseline_jpeg), ("png", is_png))
        for fmt, usable in formats:
            path = "/imageproxy/%s?size=%d&fmt=%s" % (proxy_id, ART_SIZE, fmt)
            status, headers, body = net.http(self.host, self.port, "GET", path, self.token)
            if status == 200 and usable(body):
                return ("png" if fmt == "png" else "jpg"), body
            print("art: fmt=%s -> HTTP %d, %d bytes, usable=%s" % (
                fmt, status, len(body), status == 200 and usable(body)))
        raise NetError("no usable cover art")

    def execute(self, target, name, arg):
        pid = target["player_id"]
        qid = self._qid or pid
        if name == "play_pause":
            self._call(CMD_PLAY_PAUSE, {"queue_id": qid})
        elif name == "next":
            self._call(CMD_NEXT, {"queue_id": qid})
        elif name == "previous":
            self._call(CMD_PREVIOUS, {"queue_id": qid})
        elif name == "seek":
            self._call(CMD_SEEK, {"queue_id": qid, "position": int(arg)})
        elif name == "volume_set":
            self._call(target.get("volume_cmd") or CMD_VOLUME_SET,
                       {"player_id": pid, "volume_level": arg})
        elif name == "volume_step":
            self._call(CMD_VOLUME_UP if arg > 0 else CMD_VOLUME_DOWN, {"player_id": pid})
