"""Tests for LightGui LVGL screen using a lightweight mock lvgl module."""

from entities.light import LightHandler
from gui.discovery import discover_handlers as discover_guis
from gui.lightgui import LightGui


class _FakeWidget:
    def __init__(self, kind, parent=None):
        self.kind = kind
        self.parent = parent
        self.styles = {}
        self.events = {}
        self.value = 0
        self.text = ""
        self.size = (0, 0)
        self.align_args = None
        self.angles = None
        self.range = None

    def set_size(self, w, h):
        self.size = (w, h)

    def align(self, align_mode, x, y):
        self.align_args = (align_mode, x, y)

    def set_bg_angles(self, start, end):
        self.angles = (start, end)

    def set_range(self, lo, hi):
        self.range = (lo, hi)

    def set_value(self, val):
        self.value = val

    def get_value(self):
        return self.value

    def set_text(self, text):
        self.text = text

    def add_event_cb(self, cb, evt, user_data):
        self.events[evt] = cb

    def trigger(self, evt, event_obj=None):
        if evt in self.events:
            self.events[evt](event_obj)

    def __getattr__(self, name):
        if name.startswith("set_style_"):
            def _setter(*args):
                self.styles[name] = args
            return _setter
        raise AttributeError(name)


class _FakeLV:
    RADIUS_CIRCLE = 9999

    class ALIGN:
        CENTER = "CENTER"

    class PART:
        MAIN = "MAIN"
        INDICATOR = "INDICATOR"

    class OPA:
        COVER = 255
        TRANSP = 0
        _80 = 204

    class EVENT:
        VALUE_CHANGED = "VALUE_CHANGED"
        PRESSED = "PRESSED"
        CLICKED = "CLICKED"
        KEY = "KEY"

    class KEY:
        LEFT = "LEFT"
        RIGHT = "RIGHT"
        ENTER = "ENTER"

    @staticmethod
    def color_hex(val):
        return ("hex", val)

    @staticmethod
    def color_hsv_to_rgb(h, s, v):
        return ("hsv", h, s, v)

    @staticmethod
    def obj(parent=None):
        return _FakeWidget("obj", parent)

    @staticmethod
    def arc(parent=None):
        return _FakeWidget("arc", parent)

    @staticmethod
    def btn(parent=None):
        return _FakeWidget("btn", parent)

    @staticmethod
    def label(parent=None):
        return _FakeWidget("label", parent)


def test_gui_discovery():
    guis = discover_guis()
    assert "light" in guis
    assert guis["light"] is LightGui
    print("PASS: test_gui_discovery")


def test_icon_single_vs_group():
    lv = _FakeLV()
    single = LightGui(LightHandler("light.officelight"), lv_mod=lv)
    single.build()
    assert single.get_icon_name() == "mdi:lightbulb"
    assert single.icon_label.text == "mdi:lightbulb"

    grp = LightGui(LightHandler("group.office_lights"), lv_mod=lv)
    grp.build()
    assert grp.get_icon_name() == "mdi:lightbulb-group"
    assert grp.icon_label.text == "mdi:lightbulb-group"

    class _LightstripProvider:
        def get_icon_override(self, _entity):
            return "mdi:lightstrip"

    strip = LightGui(LightHandler("light.strip", provider=_LightstripProvider()), lv_mod=lv)
    strip.build()
    assert strip.get_icon_name() == "mdi:lightstrip"
    assert strip.icon_label.text == "mdi:lightstrip"
    print("PASS: test_icon_single_vs_group")


def test_tap_glow_toggle_and_rotary():
    lv = _FakeLV()
    light = LightHandler("light.officelight")
    gui = LightGui(light, lv_mod=lv)
    gui.build()

    assert gui.screen.size == (360, 360)
    assert gui.brightness_arc.angles == (195, 345)
    assert gui.color_arc.angles == (15, 165)

    # Initially off, brightness focused with glow
    assert gui.status_label.text == "OFF"
    assert gui.active_control == "brightness"
    assert gui.brightness_arc.styles["set_style_shadow_width"] == (22, 0)
    assert gui.color_arc.styles["set_style_shadow_width"] == (0, 0)

    # Tap center icon -> toggles light ON
    gui.center_btn.trigger(lv.EVENT.CLICKED)
    assert light.get_state()["on"] is True
    assert gui.status_label.text == "50%"

    # Rotary tick on brightness -> 50% -> 55%
    gui.on_rotary(1)
    assert abs(light.get_state()["brightness"] - 0.55) < 1e-6
    assert gui.brightness_arc.value == 55
    assert gui.status_label.text == "55%"

    # Tap color arc -> moves glow to color arc, rotary tunes hue
    gui.color_arc.set_value(120)
    gui.color_arc.trigger(lv.EVENT.VALUE_CHANGED)
    assert gui.active_control == "color"
    assert gui.color_arc.styles["set_style_shadow_width"] == (22, 0)
    assert gui.brightness_arc.styles["set_style_shadow_width"] == (0, 0)
    assert light.get_state()["hue"] == 120.0

    gui.on_rotary(2)  # +20 deg
    assert light.get_state()["hue"] == 140.0
    assert gui.color_arc.value == 140

    # Tap white spot on right (value <= 0) -> pure white (saturation 0.0)
    gui.color_arc.set_value(-10)
    gui.color_arc.trigger(lv.EVENT.VALUE_CHANGED)
    assert light.get_state()["saturation"] == 0.0
    assert gui.color_arc.value == -15
    print("PASS: test_tap_glow_toggle_and_rotary")


if __name__ == "__main__":
    test_gui_discovery()
    test_icon_single_vs_group()
    test_tap_glow_toggle_and_rotary()
    print("ALL LIGHTGUI TESTS PASSED")
