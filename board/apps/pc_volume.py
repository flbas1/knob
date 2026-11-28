"""PC control app (HID mode): knob = volume, touch buttons = mute / media keys.

Install on the board as /apps/pc_volume.py. Only useful when the knob was booted
as a HID device (see boot.py / hid.py / myBoot.py).
"""
import lvgl as lv
import hid

WHITE = lv.color_hex(0xFFFFFF)
GREY = lv.color_hex(0x8090A0)
ACCENT = lv.color_hex(0x00A0FF)
BTN = lv.color_hex(0x1E2A36)

_status = None
_last = None


def _label(parent, text, dy, color=WHITE):
    lbl = lv.label(parent)
    lbl.set_text(text)
    lbl.set_style_text_color(color, 0)
    lbl.align(lv.ALIGN.CENTER, 0, dy)
    return lbl


def _refresh_status():
    if hid.connected():
        _status.set_text("USB: host connected")
    else:
        _status.set_text("USB: waiting for host")


def _send(usage, what):
    try:
        ok = hid.press(usage)
    except Exception as e:
        _last.set_text("send failed")
        print("hid send error:", e)
        return
    _last.set_text(what if ok else "HID not running")
    _refresh_status()


def _make_cb(usage, what):
    def cb(e):
        _send(usage, what)
    return cb


def _button(root, text, dx, dy, usage, what):
    b = lv.obj(root)
    b.set_size(105, 46)
    b.set_style_radius(14, 0)
    b.set_style_bg_color(BTN, 0)
    b.set_style_border_width(0, 0)
    b.align(lv.ALIGN.CENTER, dx, dy)
    lbl = lv.label(b)
    lbl.set_text(text)
    lbl.set_style_text_color(WHITE, 0)
    lbl.center()
    b.add_event_cb(_make_cb(usage, what), lv.EVENT.CLICKED, None)


def _on_knob(delta):
    # delta = clicks since the last tick (signed); a fast spin sends several steps
    n = delta if delta > 0 else -delta
    if delta > 0:
        hid.press(hid.VOL_UP, n)
        _last.set_text("Volume up x%d" % n if n > 1 else "Volume up")
    else:
        hid.press(hid.VOL_DOWN, n)
        _last.set_text("Volume down x%d" % n if n > 1 else "Volume down")
    _refresh_status()


def start(hw, cfg):
    global _status, _last
    root = hw.root
    _label(root, "PC control", -130, ACCENT)
    _status = _label(root, "", -98, GREY)

    _button(root, "Mute", -58, -45, hid.MUTE, "Mute")
    _button(root, "Play/Pause", 58, -45, hid.PLAY_PAUSE, "Play/Pause")
    _button(root, "Prev", -58, 12, hid.PREV, "Previous")
    _button(root, "Next", 58, 12, hid.NEXT, "Next")

    _last = _label(root, "Turn the knob for volume", 75)
    _refresh_status()
    hw.set_knob_handler(_on_knob)
    hw.add_tick(hid.service)     # sends each key-up from a later tick


def stop(hw):
    hw.set_knob_handler(None)
    hw.remove_tick(hid.service)
