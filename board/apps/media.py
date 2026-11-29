"""Music Assistant app: volume ring, now playing, transport, speaker/group switching.

cfg (from config.json):
  ma:      {"host": "192.168.1.20", "port": 8095, "token": "$ma_token"}
  targets: [{"name": "Living room", "player_id": "..."},
            {"name": "Whole house", "player_id": "...", "volume_cmd": "players/cmd/group_volume"}]
  volume_step (default 2), seek_step (default 5)

The ring around the edge is the volume (clockwise = louder; drag it with a finger, too).
Knob: volume. Tap the track info to switch the knob to seeking and back.
Tap the pill at the top to cycle through speakers / groups.
"""
import time
import lvgl as lv
import ma

WHITE = lv.color_hex(0xFFFFFF)
GREY = lv.color_hex(0x8090A0)
DARK = lv.color_hex(0x1E2A36)
ACCENT = lv.color_hex(0x00A0FF)

S = {}        # app state, rebuilt on every start()


def _trunc(text, n):
    text = text or ""
    return text if len(text) <= n else text[:n - 3] + "..."


def _mmss(sec):
    if sec is None:
        return "--:--"
    sec = int(sec)
    if sec < 0:
        sec = 0
    return "%d:%02d" % (sec // 60, sec % 60)


def _label(parent, text, dy, color=WHITE):
    lbl = lv.label(parent)
    lbl.set_text(text)
    lbl.set_style_text_color(color, 0)
    lbl.align(lv.ALIGN.CENTER, 0, dy)
    return lbl


def _set(key, text):
    """Update a label only when its text changed (avoids needless redraws)."""
    if S["cache"].get(key) != text:
        S["cache"][key] = text
        S[key].set_text(text)


def _plain(obj):
    obj.set_style_bg_opa(0, 0)
    obj.set_style_border_width(0, 0)
    obj.set_style_pad_all(0, 0)


def _queue_id():
    snap = S.get("snap") or {}
    return snap.get("queue_id") or S["targets"][S["ti"]]["player_id"]


def _show_mode():
    if S["seek"]:
        _set("mode", "Seek %+ds / click" % S["seek_step"])
    else:
        _set("mode", "Volume %d%%" % S["vol"])


def _use_target():
    t = S["targets"][S["ti"]]
    S["client"].set_target(t["player_id"], t.get("volume_cmd"))
    S["snap"] = None
    _set("pill", _trunc(t.get("name", "Speaker"), 22))
    _set("title", "Loading...")
    _set("artist", "")
    _set("time", "")


def _refresh_time(now):
    snap = S.get("snap")
    if not snap or not snap.get("ok"):
        return
    elapsed = snap.get("elapsed")
    duration = snap.get("duration")
    if S["seek_to"] is not None:
        elapsed = S["seek_to"]
    elif elapsed is not None and snap.get("state") == "playing":
        elapsed += time.ticks_diff(now, snap["at"]) / 1000
    if elapsed is None:
        _set("time", "")
        return
    if duration and elapsed > duration:
        elapsed = duration
    S["elapsed_now"] = elapsed
    if duration:
        _set("time", "%s / %s" % (_mmss(elapsed), _mmss(duration)))
    else:
        _set("time", _mmss(elapsed))


def _apply(snap, now):
    if not snap.get("ok"):
        _set("title", _trunc(snap.get("error", "..."), 26))
        _set("artist", "")
        _set("time", "")
        return
    _set("title", _trunc(snap.get("title") or "Nothing playing", 26))
    _set("artist", _trunc(snap.get("artist") or snap.get("album") or "", 30))
    _set("play", "Pause" if snap.get("state") == "playing" else "Play")
    vol = snap.get("volume")
    if vol is not None and time.ticks_diff(now, S["vol_user_ms"]) > 1500:
        vol = int(vol)
        if vol != S["vol"]:
            S["vol"] = vol
            S["ring"].set_value(vol)
            _show_mode()
    _refresh_time(now)


def _tick():
    now = time.ticks_ms()
    client = S["client"]
    snap = client.snapshot()
    if snap is not S["snap"]:
        S["snap"] = snap
        _apply(snap, now)
    if time.ticks_diff(now, S["clock"]) >= 500:
        S["clock"] = now
        _refresh_time(now)
    if S["seek_to"] is not None and time.ticks_diff(now, S["seek_at"]) >= 300:
        pos = S["seek_to"]
        S["seek_to"] = None
        client.command(ma.CMD_SEEK, {"queue_id": _queue_id(), "position": pos})


def _set_volume(v):
    if v < 0:
        v = 0
    if v > 100:
        v = 100
    S["vol"] = v
    S["vol_user_ms"] = time.ticks_ms()
    S["ring"].set_value(v)
    S["client"].set_volume(v)
    _show_mode()


def _on_knob(delta):
    if S["seek"]:
        base = S["seek_to"] if S["seek_to"] is not None else S.get("elapsed_now", 0)
        dur = (S.get("snap") or {}).get("duration")
        pos = base + delta * S["seek_step"]
        if pos < 0:
            pos = 0
        if dur and pos > dur - 1:
            pos = dur - 1
        S["seek_to"] = int(pos)
        S["seek_at"] = time.ticks_ms()
        _set("time", _mmss(pos) + (" / " + _mmss(dur) if dur else ""))
    else:
        _set_volume(S["vol"] + delta * S["volume_step"])


def _ring_changed(e):
    _set_volume(S["ring"].get_value())


def _toggle_mode(e):
    S["seek"] = not S["seek"]
    _show_mode()


def _cycle(e):
    S["ti"] = (S["ti"] + 1) % len(S["targets"])
    _use_target()


def _make_cmd_cb(command):
    def cb(e):
        S["client"].command(command, {"queue_id": _queue_id()})
    return cb


def _button(root, key, text, dx, dy, command):
    b = lv.obj(root)
    b.set_size(56, 40)
    b.set_style_radius(20, 0)
    b.set_style_bg_color(DARK, 0)
    b.set_style_border_width(0, 0)
    b.set_style_pad_all(0, 0)
    b.align(lv.ALIGN.CENTER, dx, dy)
    lbl = lv.label(b)
    lbl.set_text(text)
    lbl.set_style_text_color(WHITE, 0)
    lbl.center()
    b.add_event_cb(_make_cmd_cb(command), lv.EVENT.CLICKED, None)
    S[key] = lbl


def start(hw, cfg):
    S.clear()
    root = hw.root
    ma_cfg = cfg.get("ma") or {}
    targets = cfg.get("targets") or []
    problem = None
    if not ma_cfg.get("host") or not ma_cfg.get("token"):
        problem = "Music: set ma host/token"
    elif not targets:
        problem = "Music: no targets set"
    elif not hw.net["ok"]:
        problem = "Music needs Wi-Fi"
    if problem:
        _label(root, problem, 0)
        return

    S["targets"] = targets
    S["ti"] = 0
    S["volume_step"] = cfg.get("volume_step", 2)
    S["seek_step"] = cfg.get("seek_step", 5)
    S["seek"] = False
    S["seek_to"] = None
    S["seek_at"] = 0
    S["vol"] = 0
    S["vol_user_ms"] = time.ticks_add(time.ticks_ms(), -5000)
    S["snap"] = None
    S["clock"] = 0
    S["cache"] = {}

    # Volume ring around the edge, starting at the top, clockwise = louder
    ring = lv.arc(root)
    ring.set_size(344, 344)
    ring.center()
    ring.set_rotation(270)
    ring.set_bg_angles(0, 360)
    ring.set_range(0, 100)
    ring.set_value(0)
    ring.set_style_arc_width(14, lv.PART.MAIN)
    ring.set_style_arc_width(14, lv.PART.INDICATOR)
    ring.set_style_arc_color(DARK, lv.PART.MAIN)
    ring.set_style_arc_color(ACCENT, lv.PART.INDICATOR)
    ring.set_style_bg_color(ACCENT, lv.PART.KNOB)
    ring.add_event_cb(_ring_changed, lv.EVENT.VALUE_CHANGED, None)
    S["ring"] = ring

    # Speaker / group pill (tap to cycle)
    pill = lv.obj(root)
    pill.set_size(170, 28)
    pill.set_style_radius(14, 0)
    pill.set_style_bg_color(DARK, 0)
    pill.set_style_border_width(0, 0)
    pill.set_style_pad_all(0, 0)
    pill.align(lv.ALIGN.CENTER, 0, -128)
    S["pill"] = lv.label(pill)
    S["pill"].set_style_text_color(WHITE, 0)
    S["pill"].center()
    pill.add_event_cb(_cycle, lv.EVENT.CLICKED, None)

    S["mode"] = _label(root, "", -97, GREY)

    # Track info (tap to switch the knob between volume and seek)
    info = lv.obj(root)
    info.set_size(250, 100)
    _plain(info)
    info.align(lv.ALIGN.CENTER, 0, -15)
    S["title"] = lv.label(info)
    S["title"].set_style_text_color(WHITE, 0)
    S["title"].align(lv.ALIGN.CENTER, 0, -30)
    try:
        S["title"].set_style_text_font(lv.font_montserrat_24, 0)   # only if built in
    except Exception:
        pass
    S["artist"] = lv.label(info)
    S["artist"].set_style_text_color(GREY, 0)
    S["artist"].align(lv.ALIGN.CENTER, 0, 2)
    S["time"] = lv.label(info)
    S["time"].set_style_text_color(WHITE, 0)
    S["time"].align(lv.ALIGN.CENTER, 0, 32)
    info.add_event_cb(_toggle_mode, lv.EVENT.CLICKED, None)

    _button(root, "prev", "Prev", -64, 85, ma.CMD_PREVIOUS)
    _button(root, "play", "Play", 0, 85, ma.CMD_PLAY_PAUSE)
    _button(root, "next", "Next", 64, 85, ma.CMD_NEXT)

    client = ma.Client(ma_cfg["host"], ma_cfg.get("port", 8095), ma_cfg["token"])
    S["client"] = client
    client.start()
    _use_target()
    _show_mode()

    hw.set_knob_handler(_on_knob)
    hw.add_tick(_tick)


def stop(hw):
    hw.set_knob_handler(None)
    hw.remove_tick(_tick)
    client = S.get("client")
    if client is not None:
        client.stop()
