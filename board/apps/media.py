"""Media app, 80s tape-deck style: amber volume ring, spinning reels, VFD time window, steel keys.

One app, two backends, chosen per entry in the config:

  backend: music_assistant   targets have player_id (players and groups)
  backend: home_assistant    targets have entity_id (media_player.xxx: TVs, Apple TV, ...)

cfg:
  backend:       music_assistant (default) | home_assistant
  server:        {host: 192.168.1.200, port: 8095, token: $ma_token}   (port is optional)
  targets:       [{name: Living room, player_id: ...}, ...]
  volume_step:   percent per click, absolute-volume players (default 2)
  seek_step:     seconds per knob click while seeking (default 5)
  skip_seconds:  seconds for a tap on << or >> (default 10)
  ring_touch:    true lets a finger drag the volume ring (default false: taps on it are ignored)

Knob: volume (clockwise = louder). Tap the track info or the time window to switch the knob to
seeking and back. Tap the name plate at the top to cycle through the targets.
Keys:  <<  tap = back skip_seconds, hold = previous track
       > / ||  play / pause (lit amber while playing)
       >>  tap = forward skip_seconds, hold = next track
On players that cannot seek (many TVs), a tap on << or >> changes track instead.
Players that only support volume up/down get one step per click and an empty ring.
Cover art is shown for Music Assistant (via its image proxy); Home Assistant targets get a
placeholder for now.
"""
import sys
import time
import lvgl as lv

# ---- palette ----
BLACK = lv.color_hex(0x000000)
AMBER = lv.color_hex(0xFFB000)
AMBER_DIM = lv.color_hex(0x7A5600)
CREAM = lv.color_hex(0xE8E0C8)
CREAM_DIM = lv.color_hex(0x8A8472)
STEEL = lv.color_hex(0x2A2E33)
STEEL_LT = lv.color_hex(0x4A5058)
TRACK = lv.color_hex(0x1C1F23)
WINDOW = lv.color_hex(0x120C02)

# ---- layout (pixels from the screen centre; the volume ring's inner edge is at radius 158) ----
PILL_Y = -128
MODE_Y = -104
ART_Y = -46
ART_SIZE = 88
ART_SCALE = 141              # the server image is 160 px; 256 * 88 / 160
REEL_DX = 88
REEL_D = 52
INFO_Y = 24                  # title and artist
VFD_Y = 60
KEYS_Y = 102
KEY_W = 56
KEY_H = 36
KEY_GAP = 8
SPIN_MS = 120                # reel animation step
SPIN_DEG = 20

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


def _label(parent, text, dy, color=CREAM):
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


def _inert(obj):
    """Make a decorative object ignore touches (best effort: this binding may not have the call)."""
    try:
        obj.remove_flag(lv.obj.FLAG.CLICKABLE)
    except Exception:
        pass


def _glyph(name, fallback):
    try:
        return getattr(lv.SYMBOL, name)
    except Exception:
        return fallback


def _show_mode():
    if S["seek"]:
        if S["can_seek"]:
            _set("mode", "SEEK %+ds" % S["seek_step"])
        else:
            _set("mode", "NO SEEK")
    elif S["vmode"] == "set":
        _set("mode", "VOL %d%%" % S["vol"])
    elif S["vmode"] == "step":
        _set("mode", "VOL STEPS")
    else:
        _set("mode", "NO VOL")


def _set_playing(playing):
    """The play key shows pause while playing and is lit amber, like a pressed deck key."""
    if playing == S["playing"]:
        return
    S["playing"] = playing
    S["play_lbl"].set_text(S["glyph_pause"] if playing else S["glyph_play"])
    S["play_lbl"].set_style_text_color(BLACK if playing else CREAM, 0)
    S["play_key"].set_style_bg_color(AMBER if playing else STEEL, 0)


def _use_target():
    t = S["targets"][S["ti"]]
    S["client"].set_target(t)
    S["snap"] = None
    S["vmode"] = "set"
    S["can_seek"] = True
    S["art_seen"] = None
    _clear_art()
    _note("")
    _set("pill", _trunc(t.get("name", "Target").upper(), 18))
    _set("title", "LOADING...")
    _set("artist", "")
    _set("time", "--:-- / --:--")
    _set_playing(False)


# ---------------- cover art ----------------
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


# ---------------- state -> screen ----------------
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
        _set("time", "--:-- / --:--")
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
        _set("time", "--:-- / --:--")
        _set_playing(False)
        return
    S["unavail"] = snap.get("state") in ("unavailable", "unknown")
    if S["unavail"]:
        _set("title", "UNAVAILABLE")
        _set("artist", _trunc(snap.get("player_name") or "", 30))
        _set("time", "--:-- / --:--")
        _set_playing(False)
        return
    _set("title", _trunc(snap.get("title") or "NOTHING PLAYING", 26))
    _set("artist", _trunc(snap.get("artist") or snap.get("album") or "", 30))
    _set_playing(snap.get("state") == "playing")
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


def _spin(now):
    """Turn the reels while a song plays."""
    if not S["playing"] or time.ticks_diff(now, S["spin_at"]) < SPIN_MS:
        return
    S["spin_at"] = now
    S["deg"] = (S["deg"] + SPIN_DEG) % 360
    for arc, base in S["spokes"]:
        arc.set_rotation((base + S["deg"]) % 360)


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
    _spin(now)


# ---------------- input ----------------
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


def _seek_relative(seconds):
    """Move the (debounced) seek target by some seconds; consecutive taps add up."""
    base = S["seek_to"] if S["seek_to"] is not None else S.get("elapsed_now", 0)
    dur = (S.get("snap") or {}).get("duration")
    pos = base + seconds
    if pos < 0:
        pos = 0
    if dur and pos > dur - 1:
        pos = dur - 1
    S["seek_to"] = int(pos)
    S["seek_at"] = time.ticks_ms()
    _set("time", _mmss(pos) + (" / " + _mmss(dur) if dur else ""))


def _on_knob(delta):
    if S.get("unavail"):
        return                       # the device is offline: nothing to control
    if S["seek"]:
        if S["can_seek"]:
            _seek_relative(delta * S["seek_step"])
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


def _rew_tap(e):
    if S["can_seek"]:
        _seek_relative(-S["skip_seconds"])
    else:
        S["client"].previous()


def _ff_tap(e):
    if S["can_seek"]:
        _seek_relative(S["skip_seconds"])
    else:
        S["client"].next()


def _rew_hold(e):
    S["client"].previous()


def _ff_hold(e):
    S["client"].next()


def _play_tap(e):
    S["client"].play_pause()


# ---------------- building the screen ----------------
def _key(root, name, glyph, dx, tap, hold=None):
    k = lv.obj(root)
    k.set_size(KEY_W, KEY_H)
    k.set_style_radius(6, 0)
    k.set_style_bg_color(STEEL, 0)
    k.set_style_border_width(2, 0)
    k.set_style_border_color(STEEL_LT, 0)
    k.set_style_pad_all(0, 0)
    k.align(lv.ALIGN.CENTER, dx, KEYS_Y)
    lbl = lv.label(k)
    lbl.set_text(glyph)
    lbl.set_style_text_color(CREAM, 0)
    try:
        lbl.set_style_text_font(lv.font_montserrat_24, 0)      # only if built in
    except Exception:
        pass
    lbl.center()
    tap_event = getattr(lv.EVENT, "SHORT_CLICKED", lv.EVENT.CLICKED)    # not fired after a long press
    k.add_event_cb(_safe(tap), tap_event, None)
    if hold is not None:
        k.add_event_cb(_safe(hold), lv.EVENT.LONG_PRESSED, None)
    S[name + "_key"] = k
    S[name + "_lbl"] = lbl


def _reel(root, dx):
    ring = lv.arc(root)
    ring.set_size(REEL_D, REEL_D)
    ring.align(lv.ALIGN.CENTER, dx, ART_Y)
    ring.set_bg_angles(0, 360)
    ring.set_range(0, 100)
    ring.set_value(0)
    ring.set_style_arc_width(4, lv.PART.MAIN)
    ring.set_style_arc_color(STEEL_LT, lv.PART.MAIN)
    ring.set_style_opa(0, lv.PART.KNOB)
    _inert(ring)
    for base in (0, 120, 240):
        spoke = lv.arc(root)
        spoke.set_size(REEL_D - 18, REEL_D - 18)
        spoke.align(lv.ALIGN.CENTER, dx, ART_Y)
        spoke.set_bg_angles(0, 36)
        spoke.set_rotation(base)
        spoke.set_range(0, 100)
        spoke.set_value(0)
        spoke.set_style_arc_width((REEL_D - 18) // 2, lv.PART.MAIN)    # a filled wedge
        spoke.set_style_arc_color(CREAM_DIM, lv.PART.MAIN)
        spoke.set_style_opa(0, lv.PART.KNOB)
        _inert(spoke)
        S["spokes"].append((spoke, base))
    hub = lv.obj(root)
    hub.set_size(12, 12)
    hub.set_style_radius(lv.RADIUS_CIRCLE, 0)
    hub.set_style_bg_color(STEEL_LT, 0)
    hub.set_style_border_width(0, 0)
    hub.set_style_pad_all(0, 0)
    hub.align(lv.ALIGN.CENTER, dx, ART_Y)
    _inert(hub)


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
    S["skip_seconds"] = cfg.get("skip_seconds", 10)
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
    S["playing"] = False
    S["spokes"] = []
    S["deg"] = 0
    S["spin_at"] = time.ticks_add(time.ticks_ms(), -1000)
    S["glyph_play"] = _glyph("PLAY", ">")
    S["glyph_pause"] = _glyph("PAUSE", "||")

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
    ring.set_style_arc_color(TRACK, lv.PART.MAIN)
    ring.set_style_arc_color(AMBER, lv.PART.INDICATOR)
    ring.set_style_bg_color(AMBER, lv.PART.KNOB)
    ring.add_event_cb(_safe(_ring_changed), lv.EVENT.VALUE_CHANGED, None)
    if not S["ring_touch"]:
        _inert(ring)                     # not touchable at all (the callback ignores it anyway)
    S["ring"] = ring

    # The cassette window: a reel on each side of the cover art
    _reel(root, -REEL_DX)
    _reel(root, REEL_DX)

    # Cover art: a placeholder, with the image on top once it has been decoded
    art_bg = lv.obj(root)
    art_bg.set_size(ART_SIZE, ART_SIZE)
    art_bg.set_style_radius(6, 0)
    art_bg.set_style_bg_color(STEEL, 0)
    art_bg.set_style_border_width(1, 0)
    art_bg.set_style_border_color(STEEL_LT, 0)
    art_bg.set_style_pad_all(0, 0)
    art_bg.align(lv.ALIGN.CENTER, 0, ART_Y)
    _inert(art_bg)
    S["art_note"] = _label(root, "", ART_Y, CREAM_DIM)
    img = lv.image(root)
    img.align(lv.ALIGN.CENTER, 0, ART_Y)
    try:
        img.set_scale(ART_SCALE)       # 160 px from the server, shown at ART_SIZE
    except Exception:
        try:
            img.set_zoom(ART_SCALE)    # older LVGL name
        except Exception:
            pass
    img.set_style_opa(0, 0)            # hidden until there is art
    S["art_img"] = img

    # Name plate (tap to cycle targets) and the mode readout
    pill = lv.obj(root)
    pill.set_size(140, 26)
    pill.set_style_radius(5, 0)
    pill.set_style_bg_color(STEEL, 0)
    pill.set_style_border_width(1, 0)
    pill.set_style_border_color(AMBER_DIM, 0)
    pill.set_style_pad_all(0, 0)
    pill.align(lv.ALIGN.CENTER, 0, PILL_Y)
    S["pill"] = lv.label(pill)
    S["pill"].set_style_text_color(AMBER, 0)
    S["pill"].center()
    pill.add_event_cb(_safe(_cycle), lv.EVENT.CLICKED, None)
    S["mode"] = _label(root, "", MODE_Y, AMBER_DIM)

    # Track info (tap to switch the knob between volume and seek)
    info = lv.obj(root)
    info.set_size(250, 50)
    _plain(info)
    info.align(lv.ALIGN.CENTER, 0, INFO_Y)
    S["title"] = lv.label(info)
    S["title"].set_style_text_color(CREAM, 0)
    S["title"].align(lv.ALIGN.CENTER, 0, -10)
    S["artist"] = lv.label(info)
    S["artist"].set_style_text_color(CREAM_DIM, 0)
    S["artist"].align(lv.ALIGN.CENTER, 0, 10)
    info.add_event_cb(_safe(_toggle_mode), lv.EVENT.CLICKED, None)

    # VFD-style time window (also switches seek mode)
    vfd = lv.obj(root)
    vfd.set_size(150, 24)
    vfd.set_style_radius(4, 0)
    vfd.set_style_bg_color(WINDOW, 0)
    vfd.set_style_border_width(1, 0)
    vfd.set_style_border_color(AMBER_DIM, 0)
    vfd.set_style_pad_all(0, 0)
    vfd.align(lv.ALIGN.CENTER, 0, VFD_Y)
    S["time"] = lv.label(vfd)
    S["time"].set_style_text_color(AMBER, 0)
    S["time"].center()
    vfd.add_event_cb(_safe(_toggle_mode), lv.EVENT.CLICKED, None)

    # Transport keys:  <<   > / ||   >>
    _key(root, "rew", "<<", -(KEY_W + KEY_GAP), _rew_tap, _rew_hold)
    _key(root, "play", S["glyph_play"], 0, _play_tap)
    _key(root, "ff", ">>", KEY_W + KEY_GAP, _ff_tap, _ff_hold)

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
