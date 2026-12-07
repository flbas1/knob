"""Home Assistant backend for the media app (TVs, Apple TV, anything with a media_player).

Talks to Home Assistant's REST API with a long-lived access token:
    GET  /api/states/<entity_id>
    POST /api/services/media_player/<service>
Targets are media_player entities ({"name": ..., "entity_id": "media_player.theater"}).

Volume: players that support setting an absolute level get the volume ring; players that
only support volume up/down (many TVs and Apple TVs) get one step per knob click.
"""
import time
import net
from net import NetError

DEFAULT_PORT = 8123

# media_player supported_features bits (Home Assistant's MediaPlayerEntityFeature)
FEAT_SEEK = 2
FEAT_VOLUME_SET = 4
FEAT_VOLUME_STEP = 1024

_MONTHS = {"Jan": 1, "Feb": 2, "Mar": 3, "Apr": 4, "May": 5, "Jun": 6,
           "Jul": 7, "Aug": 8, "Sep": 9, "Oct": 10, "Nov": 11, "Dec": 12}


def _epoch(y, mo, d, h, mi, s):
    """Seconds since 1970-01-01 for a UTC date, independent of the platform's epoch."""
    y2 = y - 1 if mo <= 2 else y
    era = y2 // 400
    yoe = y2 - era * 400
    doy = (153 * (mo + (-3 if mo > 2 else 9)) + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return (era * 146097 + doe - 719468) * 86400 + h * 3600 + mi * 60 + s


def parse_iso(text):
    """'2026-11-29T18:02:11.123456+00:00' -> epoch seconds (UTC), or None."""
    try:
        date, rest = text.split("T")
        y, mo, d = [int(x) for x in date.split("-")]
        hh, mm, ss = [int(x) for x in rest[:8].split(":")]
        return _epoch(y, mo, d, hh, mm, ss)
    except (ValueError, AttributeError):
        return None


def parse_http_date(text):
    """'Sun, 29 Nov 2026 18:02:13 GMT' -> epoch seconds (UTC), or None."""
    try:
        parts = text.split(" ")
        hh, mm, ss = [int(x) for x in parts[4].split(":")]
        return _epoch(int(parts[3]), _MONTHS[parts[2]], int(parts[1]), hh, mm, ss)
    except (ValueError, KeyError, IndexError, AttributeError):
        return None


def summarize(obj, now, server_epoch=None):
    """Turn a Home Assistant state object into the flat dict the UI uses."""
    attrs = obj.get("attributes") or {}
    state = obj.get("state")
    snap = {"ok": True, "at": now}
    snap["player_name"] = attrs.get("friendly_name")
    snap["state"] = state
    vl = attrs.get("volume_level")
    snap["volume"] = None if vl is None else int(vl * 100 + 0.5)
    snap["muted"] = attrs.get("is_volume_muted")
    feats = attrs.get("supported_features") or 0
    if feats & FEAT_VOLUME_SET:
        snap["volume_mode"] = "set"
    elif feats & FEAT_VOLUME_STEP:
        snap["volume_mode"] = "step"
    elif vl is not None:
        snap["volume_mode"] = "set"
    else:
        snap["volume_mode"] = "none"
    snap["can_seek"] = bool(feats & FEAT_SEEK)
    snap["title"] = attrs.get("media_title")
    snap["artist"] = (attrs.get("media_artist") or attrs.get("media_series_title")
                      or attrs.get("app_name") or attrs.get("source") or "")
    snap["album"] = attrs.get("media_album_name") or ""
    snap["duration"] = attrs.get("media_duration")
    pos = attrs.get("media_position")
    if pos is not None and state == "playing" and server_epoch is not None:
        updated = parse_iso(attrs.get("media_position_updated_at"))
        if updated is not None and server_epoch > updated:
            pos = pos + (server_epoch - updated)       # the position is as of its update time
    snap["elapsed"] = pos
    snap["image"] = attrs.get("entity_picture")
    return snap


class Client(net.Worker):
    def __init__(self, host, port, token):
        super().__init__()
        self.host = host
        self.port = port
        self.token = token

    def target_id(self, target):
        return target["entity_id"]

    def _service(self, service, data):
        net.call_json(self.host, self.port, "POST", "/api/services/media_player/" + service,
                      self.token, data)

    def poll(self, target):
        obj, headers = net.call_json(self.host, self.port, "GET",
                                     "/api/states/" + target["entity_id"], self.token)
        if not isinstance(obj, dict):
            raise NetError("entity not found")
        server_epoch = parse_http_date(headers.get("date"))
        return summarize(obj, time.ticks_ms(), server_epoch)

    def execute(self, target, name, arg):
        eid = target["entity_id"]
        if name == "play_pause":
            self._service("media_play_pause", {"entity_id": eid})
        elif name == "next":
            self._service("media_next_track", {"entity_id": eid})
        elif name == "previous":
            self._service("media_previous_track", {"entity_id": eid})
        elif name == "seek":
            self._service("media_seek", {"entity_id": eid, "seek_position": int(arg)})
        elif name == "volume_set":
            self._service("volume_set", {"entity_id": eid, "volume_level": round(arg / 100, 2)})
        elif name == "volume_step":
            self._service("volume_up" if arg > 0 else "volume_down", {"entity_id": eid})
