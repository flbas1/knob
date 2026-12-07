"""Media app: volume ring, now playing, transport, speaker/TV switching.

One app, two backends, chosen per entry in the config:

  backend: music_assistant   targets have player_id (players and groups)
  backend: home_assistant    targets have entity_id (media_player.xxx: TVs, Apple TV, ...)

cfg:
  backend:      music_assistant (default) | home_assistant
  server:       {host: 192.168.1.200, port: 8095, token: $ma_token}   (port is optional)
  targets:      [{name: Living room, player_id: ...}, ...]
  volume_step:  percent per click, absolute-volume players (default 2)
  seek_step:    seconds per click while seeking (default 5)
  ring_touch:   true lets a finger drag the volume ring (default false: taps on it are ignored)

The ring around the edge is the volume (clockwise = louder; drag it with a finger too).
Knob: volume. Tap the track info to switch the knob to seeking and back.
Tap the pill at the top to cycle through the targets.
Players that only support volume up/down get one step per click and an empty ring.
Cover art is shown for Music Assistant (via its image proxy); Home Assistant targets get a
placeholder for now.
"""
import sys
import time
import lvgl as lv

WHITE = lv.color_hex(0xFFFFFF)
GREY = lv.color_hex(0x8090A0)
DARK = lv.color_hex(0x1E2A36)
ACCENT = lv.color_hex(0x00A0FF)

S = {}        # app state, rebuilt on every start()


def _safe(fn):
    """Wrap an LVGL event callback: an exception is printed, never allowed to stop the UI."""
    def wrapper(*a):
        try:
            return fn(*a)
        except Exception as e:
            sys.print_exception(e)
    return wrapper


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


def _show_mode():
    if S["seek"]:
        if S["can_seek"]:
            _set("mode", "Seek %+ds / click" % S["seek_step"])
        else:
            _set("mode", "Seek not supported")
    elif S["vmode"] == "set":
        _set("mode", "Volume %d%%" % S["vol"])
    elif S["vmode"] == "step":
        _set("mode", "Volume (steps)")
    else:
        _set("mode", "No volume control")


def _use_target():
    t = S["targets"][S["ti"]]
    S["client"].set_target(t)
    S["snap"] = None
    S["vmode"] = "set"
    S["can_seek"] = True
    S["art_seen"] = None
    _clear_art()
    _note("")
    _set("pill", _trunc(t.get("name", "Target"), 22))
    _set("title", "Loading...")
    _set("artist", "")
    _set("time", "")


def _dsc_plain(data):
    return lv.image_dsc_t({"data_size": len(data), "data": data})


def _dsc_raw(data):
    return lv.image_dsc_t({"header": {"cf": lv.COLOR_FORMAT.RAW, "w": 0, "h": 0},
                           "data_size": len(data), "data": data})


def _decode(data):
    """Hand JPEG/PNG bytes to LVGL. Returns "ok" (LVGL reports a width), "unverified" (it accepted
    the descriptor but reports width 0, which may or may not mean it cannot draw it) or None."""
    img = S["art_img"]
    first = None
    unverified = False
    for name, build in (("plain", _dsc_plain), ("raw-header", _dsc_raw)):
        try:
            dsc = build(data)
            img.set_src(dsc)
            w = img.get_src_width()
        except Exception as e:
            print("art: %s descriptor failed: %s" % (name, e))
            continue
        if first is None:
            first = dsc
        if w and w > 0:
            S["art_dsc"] = dsc            # keep both alive: LVGL only points at them
            S["art_data"] = data
            print("art: decoded with the %s descriptor (%d px wide)" % (name, w))
            return "ok"
        print("art: %s descriptor accepted but LVGL reports width %s" % (name, w))
        unverified = True
    if unverified:
        img.set_src(first)                # leave the plain form on the image
        S["art_dsc"] = first
        S["art_data"] = data
        return "unverified"
    return None


def _clear_art():
    try:
        S["art_img"].set_style_opa(0, 0)       # hide it, whatever its source is
    except Exception:
        pass


def _note(text):
    """Say why the art box is empty (the text sits under the image, so it is hidden once art shows)."""
    _set("art_note", _trunc(text, 14))


def _show_art(art):
    key, kind, data = art
    if data is None:
        _note(S["client"].art_error or "no art")
        _clear_art()
        return
    res = _decode(data)
    if res == "ok":
        _note("")
        S["art_img"].set_style_opa(255, 0)
    elif kind == "jpg" and not S["tried_png"]:
        # The JPEG decoder may be missing from this LVGL build: ask for a PNG instead
        S["tried_png"] = True
        S["client"].prefer_art("png")
        print("art: JPEG not confirmed by LVGL, asking for PNG")
        _note("trying PNG")
        _clear_art()
    elif res == "unverified":
        # Show it anyway. If it draws, it covers this note; if not, the note says what we know.
        print("art: showing the image although LVGL reports width 0")
        _note("art unverified")
        S["art_img"].set_style_opa(255, 0)
    else:
        print("art: could not decode %d bytes of %s" % (len(data), kind))
        _note("decode failed")
        _clear_art()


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
    S["unavail"] = snap.get("state") in ("unavailable", "unknown")
    if S["unavail"]:
        _set("title", "Unavailable")
        _set("artist", _trunc(snap.get("player_name") or "", 30))
        _set("time", "")
        _set("play", "Play")
        return
    _set("title", _trunc(snap.get("title") or "Nothing playing", 26))
    _set("artist", _trunc(snap.get("artist") or snap.get("album") or "", 30))
    _set("play", "Pause" if snap.get("state") == "playing" else "Play")
    vmode = snap.get("volume_mode", "set")
    changed = vmode != S["vmode"] or snap.get("can_seek", True) != S["can_seek"]
    S["vmode"] = vmode
    S["can_seek"] = snap.get("can_seek", True)
    vol = snap.get("volume")
    if vmode == "set":
        if vol is not None and time.ticks_diff(now, S["vol_user_ms"]) > 1500:
            vol = int(vol)
            if vol != S["vol"]:
                S["vol"] = vol
                S["ring"].set_value(vol)
                changed = True
    elif S["vol"] != 0:
        S["vol"] = 0
        S["ring"].set_value(0)           # no absolute level to show
    if changed:
        _show_mode()
    _refresh_time(now)


def _tick():
    now = time.ticks_ms()
    client = S["client"]
    snap = client.snapshot()
    if snap is not S["snap"]:
        S["snap"] = snap
        _apply(snap, now)
    art = client.art
    if art is not S["art_seen"]:
        S["art_seen"] = art
        if art is not None:
            _show_art(art)
    if time.ticks_diff(now, S["clock"]) >= 500:
        S["clock"] = now
        _refresh_time(now)
    if S["seek_to"] is not None and time.ticks_diff(now, S["seek_at"]) >= 300:
        pos = S["seek_to"]
        S["seek_to"] = None
        client.seek(pos)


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
    if S.get("unavail"):
        return                       # the device is offline: nothing to control
    if S["seek"]:
        if not S["can_seek"]:
            return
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
    elif S["vmode"] == "set":
        _set_volume(S["vol"] + delta * S["volume_step"])
    elif S["vmode"] == "step":
        S["client"].volume_step(delta)


def _ring_changed(e):
    if not S["ring_touch"]:
        S["ring"].set_value(S["vol"])        # taps on the ring are ignored: put it back
        return
    if S["vmode"] == "set":
        _set_volume(S["ring"].get_value())
    else:
        S["ring"].set_value(0)


def _toggle_mode(e):
    S["seek"] = not S["seek"]
    _show_mode()


def _cycle(e):
    S["ti"] = (S["ti"] + 1) % len(S["targets"])
    _use_target()


def _make_action_cb(action):
    def cb(e):
        getattr(S["client"], action)()
    return _safe(cb)


def _button(root, key, text, dx, dy, action):
    b = lv.obj(root)
    b.set_size(56, 36)
    b.set_style_radius(20, 0)
    b.set_style_bg_color(DARK, 0)
    b.set_style_border_width(0, 0)
    b.set_style_pad_all(0, 0)
    b.align(lv.ALIGN.CENTER, dx, dy)
    lbl = lv.label(b)
    lbl.set_text(text)
    lbl.set_style_text_color(WHITE, 0)
    lbl.center()
    b.add_event_cb(_make_action_cb(action), lv.EVENT.CLICKED, None)
    S[key] = lbl


def _online(hw):
    """True when Wi-Fi is up. Asks the radio, because the boot-time flag can be stale."""
    if hw.net["ok"]:
        return True
    try:
        import network
        return network.WLAN(network.STA_IF).isconnected()
    except Exception:
        return False


def start(hw, cfg):
    S.clear()
    root = hw.root
    backend = cfg.get("backend", "music_assistant")
    server = cfg.get("server") or cfg.get("ma") or {}       # "ma" is the old key name
    targets = cfg.get("targets") or []
    id_key = "entity_id" if backend == "home_assistant" else "player_id"

    problem = None
    if backend not in ("music_assistant", "home_assistant"):
        problem = "Unknown backend"
    elif not server.get("host") or not server.get("token"):
        problem = "Set server host/token"
    elif not targets:
        problem = "No targets set"
    elif [t for t in targets if not t.get(id_key)]:
        problem = "Target needs " + id_key
    elif not _online(hw):
        problem = "Needs Wi-Fi"
    if problem:
        _label(root, problem, 0)
        return

    if backend == "home_assistant":
        import ha as mod
    else:
        import ma as mod

    S["targets"] = targets
    S["ti"] = 0
    S["volume_step"] = cfg.get("volume_step", 2)
    S["seek_step"] = cfg.get("seek_step", 5)
    S["ring_touch"] = bool(cfg.get("ring_touch", False))
    S["seek"] = False
    S["seek_to"] = None
    S["seek_at"] = 0
    S["vol"] = 0
    S["vmode"] = "set"
    S["can_seek"] = True
    S["vol_user_ms"] = time.ticks_add(time.ticks_ms(), -5000)
    S["snap"] = None
    S["clock"] = time.ticks_add(time.ticks_ms(), -1000)
    S["unavail"] = False
    S["tried_png"] = False
    S["art_seen"] = None
    S["art_dsc"] = None
    S["art_data"] = None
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
    ring.add_event_cb(_safe(_ring_changed), lv.EVENT.VALUE_CHANGED, None)
    if not S["ring_touch"]:
        try:
            ring.remove_flag(lv.obj.FLAG.CLICKABLE)      # not touchable at all
        except Exception:
            pass                                          # callback above ignores it anyway
    S["ring"] = ring

    # Cover art: a placeholder square, with the image on top once it has been decoded
    art_bg = lv.obj(root)
    art_bg.set_size(112, 112)
    art_bg.set_style_radius(14, 0)
    art_bg.set_style_bg_color(DARK, 0)
    art_bg.set_style_border_width(0, 0)
    art_bg.align(lv.ALIGN.CENTER, 0, -34)
    S["art_note"] = _label(root, "", -34, GREY)
    img = lv.image(root)
    img.align(lv.ALIGN.CENTER, 0, -34)
    try:
        img.set_scale(179)             # 160 px from the server shown at about 112 px
    except Exception:
        try:
            img.set_zoom(179)          # older LVGL name
        except Exception:
            pass
    img.set_style_opa(0, 0)            # hidden until there is art
    S["art_img"] = img

    # Target pill (tap to cycle)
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
    pill.add_event_cb(_safe(_cycle), lv.EVENT.CLICKED, None)

    S["mode"] = _label(root, "", -102, GREY)

    # Track info (tap to switch the knob between volume and seek)
    info = lv.obj(root)
    info.set_size(250, 70)
    _plain(info)
    info.align(lv.ALIGN.CENTER, 0, 62)
    S["title"] = lv.label(info)
    S["title"].set_style_text_color(WHITE, 0)
    S["title"].align(lv.ALIGN.CENTER, 0, -22)
    try:
        S["title"].set_style_text_font(lv.font_montserrat_24, 0)   # only if built in
    except Exception:
        pass
    S["artist"] = lv.label(info)
    S["artist"].set_style_text_color(GREY, 0)
    S["artist"].align(lv.ALIGN.CENTER, 0, 0)
    S["time"] = lv.label(info)
    S["time"].set_style_text_color(WHITE, 0)
    S["time"].align(lv.ALIGN.CENTER, 0, 20)
    info.add_event_cb(_safe(_toggle_mode), lv.EVENT.CLICKED, None)

    _button(root, "prev", "Prev", -64, 108, "previous")
    _button(root, "play", "Play", 0, 108, "play_pause")
    _button(root, "next", "Next", 64, 108, "next")

    client = mod.Client(server["host"], server.get("port", mod.DEFAULT_PORT), server["token"])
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
