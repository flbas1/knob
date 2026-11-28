"""Demo app: two sliders. Touch selects one, the knob adjusts it.

Install on the board as /apps/sliders_demo.py
"""
import lvgl as lv

STEP = 5
WHITE = lv.color_hex(0xFFFFFF)
GREY = lv.color_hex(0x606060)
ACCENT = lv.color_hex(0x00A0FF)

NAMES = ["Brightness", "Volume"]

_hw = None
_labels = []
_sliders = []
_status = None
_state = {"active": 0}


def _make_label(parent, text, dy, color=WHITE):
    lbl = lv.label(parent)
    lbl.set_text(text)
    lbl.set_style_text_color(color, 0)
    lbl.align(lv.ALIGN.CENTER, 0, dy)
    return lbl


def _refresh(idx):
    value = _sliders[idx].get_value()
    _labels[idx].set_text("%s: %d%%" % (NAMES[idx], value))
    if idx == 0:
        _hw.set_backlight(value)


def _select(idx):
    _state["active"] = idx
    for i in range(len(_sliders)):
        colour = ACCENT if i == idx else GREY
        _sliders[i].set_style_bg_color(colour, lv.PART.INDICATOR)
        _sliders[i].set_style_bg_color(colour, lv.PART.KNOB)
    _status.set_text("Knob controls: " + NAMES[idx])


def _pressed_cb(idx):
    def cb(e):
        _select(idx)
    return cb


def _value_cb(idx):
    def cb(e):
        _refresh(idx)
    return cb


def _on_knob(delta):
    idx = _state["active"]
    s = _sliders[idx]
    value = s.get_value() + delta * STEP
    low = 5 if idx == 0 else 0
    if value < low:
        value = low
    if value > 100:
        value = 100
    s.set_value(value, False)
    _refresh(idx)          # set_value from code doesn't fire VALUE_CHANGED


def start(hw, cfg):
    global _hw, _status
    _hw = hw
    root = hw.root
    _labels.clear()
    _sliders.clear()

    _make_label(root, cfg.get("title", "Sliders"), -130)

    _labels.append(_make_label(root, "", -90))
    _labels.append(_make_label(root, "", -20))

    for dy in (-62, 8):
        s = lv.slider(root)
        s.set_size(200, 14)
        s.align(lv.ALIGN.CENTER, 0, dy)
        _sliders.append(s)

    _sliders[0].set_range(5, 100)    # never fully dark
    _sliders[0].set_value(100, False)
    _sliders[1].set_range(0, 100)
    _sliders[1].set_value(50, False)

    _status = _make_label(root, "", 60)
    _make_label(root, "Tap a slider, then turn the knob", 95, GREY)

    for i in range(len(_sliders)):
        _sliders[i].add_event_cb(_pressed_cb(i), lv.EVENT.PRESSED, None)
        _sliders[i].add_event_cb(_value_cb(i), lv.EVENT.VALUE_CHANGED, None)
        _refresh(i)

    _select(0)
    hw.set_knob_handler(_on_knob)


def stop(hw):
    hw.set_knob_handler(None)
    hw.set_backlight(100)      # leave the screen bright when leaving the app
