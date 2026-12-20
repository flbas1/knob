"""LVGL GUI for Climate entities on a 360x360 round MicroPython display."""

import sys

try:
    from knob.gui.base import EntityGui
except ImportError:
    from gui.base import EntityGui

MDI_THERMOMETER_NAME = "mdi:thermometer"
MDI_THERMOMETER_GLYPH = "\U000F050F"
MIN_TEMP = 60
MAX_TEMP = 80


def _lerp_rgb(c1, c2, t):
    r1, g1, b1 = (c1 >> 16) & 0xFF, (c1 >> 8) & 0xFF, c1 & 0xFF
    r2, g2, b2 = (c2 >> 16) & 0xFF, (c2 >> 8) & 0xFF, c2 & 0xFF
    r = int(r1 + (r2 - r1) * t)
    g = int(g1 + (g2 - g1) * t)
    b = int(b1 + (b2 - b1) * t)
    return (r << 16) | (g << 8) | b


def _temp_to_hex(temp):
    """Map 60..80 F to a smooth cool-blue -> warm-amber -> hot-red hex color."""
    t = max(0.0, min(1.0, (float(temp) - MIN_TEMP) / float(MAX_TEMP - MIN_TEMP)))
    if t < 0.5:
        return _lerp_rgb(0x2E86FF, 0xFFB703, t * 2.0)
    return _lerp_rgb(0xFFB703, 0xFF3B30, (t - 0.5) * 2.0)


class ClimateGui(EntityGui):
    """Round 360x360 LVGL thermostat with top blue->red thermal arc (60..80),
    center thermometer + room temperature readout, and rotary target tuning.
    """

    GUI_TYPE = "climate"

    def __init__(self, entity, screen=None, mdi_font=None, lv_mod=None):
        super().__init__(entity, screen=screen)
        self.mdi_font = mdi_font
        self._lv = lv_mod

        self.temp_arc = None
        self.center_btn = None
        self.icon_label = None
        self.mercury = None
        self.current_label = None
        self.target_label = None

    def _get_lv(self):
        if self._lv is None:
            import lvgl as lv
            self._lv = lv
        return self._lv

    def _disable_click_and_scroll(self, obj, lv):
        if hasattr(obj, "remove_flag") and hasattr(lv.obj, "FLAG"):
            obj.remove_flag(lv.obj.FLAG.CLICKABLE)
            obj.remove_flag(lv.obj.FLAG.SCROLLABLE)

    def _draw_thermometer(self, parent, lv):
        """Draw a vector thermometer whose mercury rises with current room temp."""
        stem = lv.obj(parent)
        stem.set_size(10, 34)
        stem.set_style_radius(5, 0)
        stem.set_style_bg_color(lv.color_hex(0x232834), 0)
        stem.set_style_bg_opa(lv.OPA.COVER, 0)
        stem.set_style_border_width(2, 0)
        stem.set_style_border_color(lv.color_hex(0xFFFFFF), 0)
        stem.align(lv.ALIGN.CENTER, 0, -24)
        self._disable_click_and_scroll(stem, lv)

        bulb = lv.obj(parent)
        bulb.set_size(20, 20)
        bulb.set_style_radius(lv.RADIUS_CIRCLE, 0)
        bulb.set_style_bg_color(lv.color_hex(0xFFFFFF), 0)
        bulb.set_style_bg_opa(lv.OPA.COVER, 0)
        bulb.set_style_border_width(0, 0)
        bulb.align(lv.ALIGN.CENTER, 0, -6)
        self._disable_click_and_scroll(bulb, lv)

        self.mercury = lv.obj(parent)
        self.mercury.set_size(6, 16)
        self.mercury.set_style_radius(3, 0)
        self.mercury.set_style_bg_color(lv.color_hex(0xFFB703), 0)
        self.mercury.set_style_bg_opa(lv.OPA.COVER, 0)
        self.mercury.set_style_border_width(0, 0)
        self.mercury.align(lv.ALIGN.CENTER, 0, -14)
        self._disable_click_and_scroll(self.mercury, lv)

    def get_icon_name(self):
        if hasattr(self.entity, "get_icon_name"):
            return self.entity.get_icon_name()
        return MDI_THERMOMETER_NAME

    def get_icon_text(self):
        name = self.get_icon_name()
        if self.mdi_font is not None and name == MDI_THERMOMETER_NAME:
            return MDI_THERMOMETER_GLYPH
        return name

    def build(self):
        """Build the 360x360 center-origin LVGL climate layout."""
        is_hardware = self._lv is None
        lv = self._get_lv()
        if self.screen is None:
            self.screen = lv.obj()

        if is_hardware and hasattr(self.screen, "set_pos"):
            self.screen.set_size(self.SCREEN_WIDTH + 2, self.SCREEN_HEIGHT + 2)
            self.screen.set_pos(-1, -1)
        else:
            self.screen.set_size(self.SCREEN_WIDTH, self.SCREEN_HEIGHT)

        if is_hardware and hasattr(lv, "screen_active"):
            act = lv.screen_active()
            if act is not None:
                act.set_style_bg_color(lv.color_hex(0x0D0F14), 0)

        self.screen.set_style_bg_color(lv.color_hex(0x0D0F14), 0)
        self.screen.set_style_bg_opa(lv.OPA.COVER, 0)
        self.screen.set_style_border_width(0, 0)
        self.screen.set_style_outline_width(0, 0)
        self.screen.set_style_pad_all(0, 0)
        self.screen.set_style_radius(0, 0)
        if hasattr(self.screen, "remove_flag") and hasattr(lv.obj, "FLAG"):
            self.screen.remove_flag(lv.obj.FLAG.SCROLLABLE)

        knob_part = getattr(lv.PART, "KNOB", None)

        # 1. Top 1/3 arc (195..345 deg): Blue (60) -> Amber (70) -> Red (80) gradient
        steps = 20
        for idx in range(steps):
            a0 = 195 + int(idx * 150 / steps)
            a1 = 195 + int((idx + 1) * 150 / steps) + 1
            if a1 > 345:
                a1 = 345
            seg_temp = MIN_TEMP + (idx + 0.5) * (MAX_TEMP - MIN_TEMP) / steps
            seg = lv.arc(self.screen)
            seg.set_size(332, 332)
            seg.align(lv.ALIGN.CENTER, 0, 0)
            seg.set_bg_angles(a0, a1)
            seg.set_style_arc_width(20, lv.PART.MAIN)
            seg.set_style_arc_color(lv.color_hex(_temp_to_hex(seg_temp)), lv.PART.MAIN)
            seg.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.INDICATOR)
            if knob_part is not None:
                seg.set_style_bg_opa(lv.OPA.TRANSP, knob_part)
            self._disable_click_and_scroll(seg, lv)

        # Endpoint labels: 60 on the left, 80 on the right
        lbl_min = lv.label(self.screen)
        lbl_min.set_text(str(MIN_TEMP))
        lbl_min.set_style_text_color(lv.color_hex(0x66B2FF), 0)
        lbl_min.align(lv.ALIGN.CENTER, -128, -22)

        lbl_max = lv.label(self.screen)
        lbl_max.set_text(str(MAX_TEMP))
        lbl_max.set_style_text_color(lv.color_hex(0xFF6B6B), 0)
        lbl_max.align(lv.ALIGN.CENTER, 128, -22)

        # Interactive target temperature arc
        self.temp_arc = lv.arc(self.screen)
        self.temp_arc.set_size(332, 332)
        self.temp_arc.align(lv.ALIGN.CENTER, 0, 0)
        self.temp_arc.set_bg_angles(195, 345)
        self.temp_arc.set_range(MIN_TEMP, MAX_TEMP)
        self.temp_arc.set_style_arc_width(20, lv.PART.MAIN)
        self.temp_arc.set_style_arc_width(20, lv.PART.INDICATOR)
        self.temp_arc.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.MAIN)
        self.temp_arc.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.INDICATOR)
        self.temp_arc.set_style_shadow_width(18, 0)
        self.temp_arc.set_style_shadow_color(lv.color_hex(0xFFB703), 0)
        self.temp_arc.set_style_shadow_opa(lv.OPA._80, 0)
        if knob_part is not None:
            self.temp_arc.set_style_bg_color(lv.color_hex(0xFFFFFF), knob_part)
            self.temp_arc.set_style_bg_opa(lv.OPA.COVER, knob_part)
            self.temp_arc.set_style_border_width(3, knob_part)
            self.temp_arc.set_style_border_color(lv.color_hex(0x0D0F14), knob_part)
            self.temp_arc.set_style_pad_all(5, knob_part)
        self.temp_arc.add_event_cb(self._on_temp_event, lv.EVENT.VALUE_CHANGED, None)

        # 2. Center thermometer + room temp button
        btn_cls = getattr(lv, "button", None) or getattr(lv, "btn", lv.obj)
        self.center_btn = btn_cls(self.screen)
        self.center_btn.set_size(152, 152)
        self.center_btn.align(lv.ALIGN.CENTER, 0, 12)
        self.center_btn.set_style_radius(lv.RADIUS_CIRCLE, 0)
        self.center_btn.add_event_cb(self._on_center_clicked, lv.EVENT.CLICKED, None)

        self.icon_label = lv.label(self.center_btn)
        self.icon_label.set_text(self.get_icon_text())
        if self.mdi_font is not None:
            self.icon_label.set_style_text_font(self.mdi_font, 0)
        elif hasattr(self.icon_label, "add_flag") and hasattr(lv.obj, "FLAG"):
            self.icon_label.add_flag(lv.obj.FLAG.HIDDEN)
            self._draw_thermometer(self.center_btn, lv)
        self.icon_label.align(lv.ALIGN.CENTER, 0, -24)

        self.current_label = lv.label(self.center_btn)
        self.current_label.align(lv.ALIGN.CENTER, 0, 20)

        self.target_label = lv.label(self.center_btn)
        self.target_label.align(lv.ALIGN.CENTER, 0, 42)

        self.screen.add_event_cb(self._on_key_event, lv.EVENT.KEY, None)

        self.refresh()
        return self.screen

    def refresh(self):
        """Sync widgets with current room temp, target temp, and HVAC mode."""
        state = self.entity.get_state()
        lv = self._get_lv()

        target = int(round(float(state.get("target_temp", 70))))
        current = int(round(float(state.get("current_temp", target))))
        is_on = bool(state.get("on", True))
        mode = str(state.get("hvac_mode", "heat")).upper()

        target_hex = _temp_to_hex(target)
        room_hex = _temp_to_hex(current)

        if self.temp_arc is not None:
            self.temp_arc.set_value(target)
            self.temp_arc.set_style_shadow_color(lv.color_hex(target_hex), 0)
            knob_part = getattr(lv.PART, "KNOB", None)
            if knob_part is not None:
                self.temp_arc.set_style_bg_color(lv.color_hex(target_hex), knob_part)

        if self.mercury is not None:
            ratio = max(0.0, min(1.0, (current - MIN_TEMP) / float(MAX_TEMP - MIN_TEMP)))
            h = 8 + int(round(ratio * 18))
            self.mercury.set_size(6, h)
            self.mercury.set_style_bg_color(lv.color_hex(room_hex), 0)
            self.mercury.align(lv.ALIGN.CENTER, 0, -6 - (h // 2))

        if self.center_btn is not None:
            bg_hex = _lerp_rgb(0x161A22, room_hex, 0.35) if is_on else 0x1E222B
            self.center_btn.set_style_bg_color(lv.color_hex(bg_hex), 0)

        if self.current_label is not None:
            self.current_label.set_text("Room %dF" % current)
        if self.target_label is not None:
            self.target_label.set_text(("Set %dF %s" % (target, mode)) if is_on else "OFF")

    def _on_temp_event(self, _evt):
        val = self.temp_arc.get_value()
        self.entity.set_target_temp(val)
        self.refresh()

    def _on_center_clicked(self, _evt):
        self.entity.toggle()
        self.refresh()

    def _on_key_event(self, evt):
        lv = self._get_lv()
        key = evt.get_key()
        if key == lv.KEY.RIGHT:
            self.on_rotary(1)
        elif key == lv.KEY.LEFT:
            self.on_rotary(-1)
        elif key == lv.KEY.ENTER:
            self.entity.toggle()
            self.refresh()

    def on_rotary(self, delta):
        """Adjust target temperature by delta degrees."""
        cur = int(round(float(self.entity.get_state().get("target_temp", 70))))
        self.entity.set_target_temp(cur + delta)
        self.refresh()


def _parse_entity_arg(argv):
    for idx, arg in enumerate(argv):
        if arg in ("-entity", "--entity") and idx + 1 < len(argv):
            return argv[idx + 1]
    return None


def main(argv=None):
    """CLI entry point: `climategui.py -entity climate.living_room`."""
    args = sys.argv[1:] if argv is None else argv
    entity_id = _parse_entity_arg(args)
    if not entity_id:
        print("Usage: climategui.py -entity <entity_id>")
        return 1

    try:
        from knob.factory import KnobFactory
    except ImportError:
        from factory import KnobFactory

    factory = KnobFactory()
    entity = factory.create_entity(entity_id)
    gui = ClimateGui(entity)
    gui.show()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
