"""LVGL GUI for Light entities on a 360x360 round MicroPython display."""

import sys

try:
    from knob.gui.base import EntityGui
except ImportError:
    from gui.base import EntityGui

# MDI icon names and Unicode codepoints (for LVGL MDI symbol fonts)
MDI_LIGHT_NAME = "mdi:lightbulb"
MDI_LIGHTS_NAME = "mdi:lightbulb-group"
MDI_LIGHT_GLYPH = "\U000F0335"   # mdi-lightbulb
MDI_LIGHTS_GLYPH = "\U000F1253"  # mdi-lightbulb-group
MDI_GLYPHS = {
    "mdi:lightbulb": MDI_LIGHT_GLYPH,
    "mdi:lightbulb-group": MDI_LIGHTS_GLYPH,
    "mdi:lightstrip": "\U000F07D6",
}


class LightGui(EntityGui):
    """Round 360x360 LVGL light controller with top brightness arc, bottom RGB arc,
    center MDI icon, tap-to-focus glow, and rotary encoder fine-tuning.
    """

    GUI_TYPE = "light"

    def __init__(self, entity, screen=None, mdi_font=None, lv_mod=None):
        super().__init__(entity, screen=screen)
        self.mdi_font = mdi_font
        self._lv = lv_mod
        self.active_control = "brightness"  # "brightness" or "color"

        self.brightness_arc = None
        self.color_arc = None
        self.center_btn = None
        self.icon_label = None
        self.status_label = None

    def _get_lv(self):
        if self._lv is None:
            import lvgl as lv
            self._lv = lv
        return self._lv

    def is_group(self):
        """Return True if the entity_id represents a Home Assistant group."""
        return str(self.entity.unique_id).startswith("group")

    def get_icon_name(self):
        """Return entity icon name (respecting provider override) or default bulb icon."""
        if hasattr(self.entity, "get_icon_name"):
            return self.entity.get_icon_name()
        return MDI_LIGHTS_NAME if self.is_group() else MDI_LIGHT_NAME

    def get_icon_text(self):
        """Return MDI glyph when an MDI font is provided, otherwise icon name."""
        name = self.get_icon_name()
        if self.mdi_font is not None:
            return MDI_GLYPHS.get(name, name)
        return name

    def _disable_click_and_scroll(self, obj, lv):
        if hasattr(obj, "remove_flag") and hasattr(lv.obj, "FLAG"):
            obj.remove_flag(lv.obj.FLAG.CLICKABLE)
            obj.remove_flag(lv.obj.FLAG.SCROLLABLE)

    def _draw_vector_bulb(self, parent, lv, dx=0, dy=-12, scale=1.0):
        """Draw a clean vector lightbulb icon using LVGL primitives."""
        bulb_d = int(34 * scale)
        bulb = lv.obj(parent)
        bulb.set_size(bulb_d, bulb_d)
        bulb.set_style_radius(lv.RADIUS_CIRCLE, 0)
        bulb.set_style_bg_color(lv.color_hex(0xFFFFFF), 0)
        bulb.set_style_bg_opa(lv.OPA.COVER, 0)
        bulb.set_style_border_width(0, 0)
        bulb.align(lv.ALIGN.CENTER, dx, dy)
        self._disable_click_and_scroll(bulb, lv)

        neck_w = int(16 * scale)
        neck_h = int(10 * scale)
        neck = lv.obj(parent)
        neck.set_size(neck_w, neck_h)
        neck.set_style_radius(2, 0)
        neck.set_style_bg_color(lv.color_hex(0xFFFFFF), 0)
        neck.set_style_bg_opa(lv.OPA.COVER, 0)
        neck.set_style_border_width(0, 0)
        neck.align(lv.ALIGN.CENTER, dx, dy + int(15 * scale))
        self._disable_click_and_scroll(neck, lv)

        base_w = int(14 * scale)
        base_h = int(5 * scale)
        base = lv.obj(parent)
        base.set_size(base_w, base_h)
        base.set_style_radius(2, 0)
        base.set_style_bg_color(lv.color_hex(0xB0B8C8), 0)
        base.set_style_bg_opa(lv.OPA.COVER, 0)
        base.set_style_border_width(0, 0)
        base.align(lv.ALIGN.CENTER, dx, dy + int(22 * scale))
        self._disable_click_and_scroll(base, lv)

    def _make_half_container(self, lv, y_pos):
        """Create a 360x180 transparent container so top/bottom arcs never steal touches."""
        box = lv.obj(self.screen)
        box.set_size(self.SCREEN_WIDTH, self.SCREEN_HEIGHT // 2)
        if hasattr(box, "set_pos"):
            box.set_pos(0, y_pos)
        box.set_style_bg_opa(lv.OPA.TRANSP, 0)
        box.set_style_border_width(0, 0)
        box.set_style_pad_all(0, 0)
        box.set_style_radius(0, 0)
        if hasattr(box, "remove_flag") and hasattr(lv.obj, "FLAG"):
            box.remove_flag(lv.obj.FLAG.CLICKABLE)
            box.remove_flag(lv.obj.FLAG.SCROLLABLE)
        return box

    def build(self):
        """Build the 360x360 center-origin LVGL layout."""
        is_hardware = self._lv is None
        lv = self._get_lv()
        if self.screen is None:
            self.screen = lv.obj()

        if is_hardware and hasattr(self.screen, "set_pos"):
            # Overscan by 1px on all sides on real hardware to eliminate edge artifacts.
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

        # 1. Top half: Brightness arc (195 deg to 345 deg) inside top clip box
        top_box = self._make_half_container(lv, 0)
        self.brightness_arc = lv.arc(top_box)
        self.brightness_arc.set_size(336, 336)
        self.brightness_arc.align(lv.ALIGN.CENTER, 0, 90)
        self.brightness_arc.set_bg_angles(195, 345)
        self.brightness_arc.set_range(0, 100)
        self.brightness_arc.set_style_arc_width(18, lv.PART.MAIN)
        self.brightness_arc.set_style_arc_width(18, lv.PART.INDICATOR)
        self.brightness_arc.set_style_arc_color(lv.color_hex(0x2A2E38), lv.PART.MAIN)
        self.brightness_arc.set_style_arc_color(lv.color_hex(0xFFD166), lv.PART.INDICATOR)
        if knob_part is not None:
            self.brightness_arc.set_style_bg_color(lv.color_hex(0xFFFFFF), knob_part)
            self.brightness_arc.set_style_bg_opa(lv.OPA.COVER, knob_part)
            self.brightness_arc.set_style_pad_all(4, knob_part)
        self.brightness_arc.add_event_cb(self._on_brightness_event, lv.EVENT.VALUE_CHANGED, None)
        self.brightness_arc.add_event_cb(self._on_brightness_pressed, lv.EVENT.PRESSED, None)

        # 2. Bottom half: White spot on right (15..27 deg) + RGB rainbow (27..165 deg)
        bot_box = self._make_half_container(lv, self.SCREEN_HEIGHT // 2)
        white_seg = lv.arc(bot_box)
        white_seg.set_size(336, 336)
        white_seg.align(lv.ALIGN.CENTER, 0, -90)
        white_seg.set_bg_angles(15, 27)
        white_seg.set_style_arc_width(18, lv.PART.MAIN)
        white_seg.set_style_arc_color(lv.color_hex(0xFFFFFF), lv.PART.MAIN)
        white_seg.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.INDICATOR)
        if knob_part is not None:
            white_seg.set_style_bg_opa(lv.OPA.TRANSP, knob_part)
        self._disable_click_and_scroll(white_seg, lv)

        for seg_idx in range(14):
            a0 = 27 + seg_idx * 10
            a1 = min(165, a0 + 11)
            seg_hue = int((seg_idx + 0.5) * 360 / 14) % 360
            seg = lv.arc(bot_box)
            seg.set_size(336, 336)
            seg.align(lv.ALIGN.CENTER, 0, -90)
            seg.set_bg_angles(a0, a1)
            seg.set_style_arc_width(18, lv.PART.MAIN)
            seg.set_style_arc_color(lv.color_hsv_to_rgb(seg_hue, 100, 100), lv.PART.MAIN)
            seg.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.INDICATOR)
            if knob_part is not None:
                seg.set_style_bg_opa(lv.OPA.TRANSP, knob_part)
            self._disable_click_and_scroll(seg, lv)

        self.color_arc = lv.arc(bot_box)
        self.color_arc.set_size(336, 336)
        self.color_arc.align(lv.ALIGN.CENTER, 0, -90)
        self.color_arc.set_bg_angles(15, 165)
        self.color_arc.set_range(-30, 360)
        self.color_arc.set_style_arc_width(18, lv.PART.MAIN)
        self.color_arc.set_style_arc_width(18, lv.PART.INDICATOR)
        self.color_arc.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.MAIN)
        self.color_arc.set_style_arc_opa(lv.OPA.TRANSP, lv.PART.INDICATOR)
        if knob_part is not None:
            self.color_arc.set_style_bg_color(lv.color_hex(0xFFFFFF), knob_part)
            self.color_arc.set_style_bg_opa(lv.OPA.COVER, knob_part)
            self.color_arc.set_style_border_width(3, knob_part)
            self.color_arc.set_style_border_color(lv.color_hex(0x0D0F14), knob_part)
            self.color_arc.set_style_pad_all(5, knob_part)
        self.color_arc.add_event_cb(self._on_color_event, lv.EVENT.VALUE_CHANGED, None)
        self.color_arc.add_event_cb(self._on_color_pressed, lv.EVENT.PRESSED, None)

        # 3. Center icon button (0, 0)
        btn_cls = getattr(lv, "button", None) or getattr(lv, "btn", lv.obj)
        self.center_btn = btn_cls(self.screen)
        self.center_btn.set_size(140, 140)
        self.center_btn.align(lv.ALIGN.CENTER, 0, 0)
        self.center_btn.set_style_radius(lv.RADIUS_CIRCLE, 0)
        self.center_btn.add_event_cb(self._on_center_clicked, lv.EVENT.CLICKED, None)

        self.icon_label = lv.label(self.center_btn)
        self.icon_label.set_text(self.get_icon_text())
        if self.mdi_font is not None:
            self.icon_label.set_style_text_font(self.mdi_font, 0)
        elif hasattr(self.icon_label, "add_flag") and hasattr(lv.obj, "FLAG"):
            self.icon_label.add_flag(lv.obj.FLAG.HIDDEN)
            if self.is_group():
                self._draw_vector_bulb(self.center_btn, lv, dx=-14, dy=-12, scale=0.8)
                self._draw_vector_bulb(self.center_btn, lv, dx=14, dy=-12, scale=0.8)
            else:
                self._draw_vector_bulb(self.center_btn, lv, dx=0, dy=-14, scale=1.0)
        self.icon_label.align(lv.ALIGN.CENTER, 0, -8)

        self.status_label = lv.label(self.center_btn)
        self.status_label.align(lv.ALIGN.CENTER, 0, 34)

        # Rotary encoder key events on screen
        self.screen.add_event_cb(self._on_key_event, lv.EVENT.KEY, None)

        self._apply_focus_glow()
        self.refresh()
        return self.screen

    def set_active_control(self, target):
        """Select 'brightness' or 'color' for rotary fine-tuning and update glow."""
        if target not in ("brightness", "color"):
            return
        self.active_control = target
        self._apply_focus_glow()

    def _apply_focus_glow(self):
        """Highlight the active arc with a glow shadow and dim the inactive one."""
        if self.brightness_arc is None or self.color_arc is None:
            return
        lv = self._get_lv()

        for name, widget, glow_hex in (
            ("brightness", self.brightness_arc, 0xFFD166),
            ("color", self.color_arc, 0x66D9EF),
        ):
            if name == self.active_control:
                widget.set_style_shadow_width(22, 0)
                widget.set_style_shadow_color(lv.color_hex(glow_hex), 0)
                widget.set_style_shadow_opa(lv.OPA._80, 0)
            else:
                widget.set_style_shadow_width(0, 0)
                widget.set_style_shadow_opa(lv.OPA.TRANSP, 0)

    def _current_lv_color(self, state):
        """Compute LVGL color from entity state HSV + brightness."""
        lv = self._get_lv()
        if not state.get("on", False):
            return lv.color_hex(0x2F3440)
        hue = int(state.get("hue", 60)) % 360
        sat = int(max(0.0, min(1.0, float(state.get("saturation", 1.0)))) * 100)
        val = int(max(0.15, min(1.0, float(state.get("brightness", 0.5)))) * 100)
        return lv.color_hsv_to_rgb(hue, sat, val)

    def refresh(self):
        """Sync all LVGL widgets with the entity's current state."""
        state = self.entity.get_state()
        lv = self._get_lv()

        brightness_pct = int(round(float(state.get("brightness", 0.5)) * 100))
        hue_deg = int(round(float(state.get("hue", 60)))) % 360
        sat = float(state.get("saturation", 1.0))

        if self.brightness_arc is not None:
            self.brightness_arc.set_value(brightness_pct)
        if self.color_arc is not None:
            is_white = sat <= 0.05
            self.color_arc.set_value(-15 if is_white else max(1, hue_deg))
            thumb_color = lv.color_hex(0xFFFFFF) if is_white else lv.color_hsv_to_rgb(hue_deg, 100, 100)
            knob_part = getattr(lv.PART, "KNOB", None)
            if knob_part is not None:
                self.color_arc.set_style_bg_color(thumb_color, knob_part)
            else:
                self.color_arc.set_style_arc_color(thumb_color, lv.PART.INDICATOR)

        if self.center_btn is not None:
            btn_color = self._current_lv_color(state)
            self.center_btn.set_style_bg_color(btn_color, 0)

        if self.status_label is not None:
            label_text = ("%d%%" % brightness_pct) if state.get("on", False) else "OFF"
            self.status_label.set_text(label_text)

    # ------------------------------------------------------------------
    # Event handlers
    # ------------------------------------------------------------------
    def _on_brightness_pressed(self, _evt):
        self.set_active_control("brightness")

    def _on_brightness_event(self, _evt):
        self.set_active_control("brightness")
        val = self.brightness_arc.get_value()
        self.entity.set_brightness(val / 100.0)
        self.refresh()

    def _on_color_pressed(self, _evt):
        self.set_active_control("color")

    def _select_white(self):
        if hasattr(self.entity, "set_white"):
            self.entity.set_white(6535)
        else:
            self.entity.set_color(54.768, 0.0)

    def _on_color_event(self, _evt):
        self.set_active_control("color")
        val = self.color_arc.get_value()
        if val <= 0:
            self._select_white()
        else:
            self.entity.set_color(val, 1.0)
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
        """Fine-tune whichever control currently has the active glow."""
        state = self.entity.get_state()
        if self.active_control == "brightness":
            cur = float(state.get("brightness", 0.5))
            new_val = max(0.0, min(1.0, cur + (delta * 0.05)))
            self.entity.set_brightness(new_val)
        else:
            cur_sat = float(state.get("saturation", 1.0))
            cur_hue = float(state.get("hue", 60.0))
            if cur_sat <= 0.05:
                if delta > 0:
                    self.entity.set_color(min(360.0, delta * 10.0), 1.0)
                else:
                    self._select_white()
            else:
                new_hue = cur_hue + (delta * 10.0)
                if new_hue <= 0.0:
                    self._select_white()
                else:
                    self.entity.set_color(new_hue % 360.0, 1.0)
        self.refresh()


def _parse_entity_arg(argv):
    """Parse `-entity <id>` or `--entity <id>` without argparse (MicroPython-safe)."""
    for idx, arg in enumerate(argv):
        if arg in ("-entity", "--entity") and idx + 1 < len(argv):
            return argv[idx + 1]
    return None


def main(argv=None):
    """CLI entry point: `lightgui.py -entity light.officelight`."""
    args = sys.argv[1:] if argv is None else argv
    entity_id = _parse_entity_arg(args)
    if not entity_id:
        print("Usage: lightgui.py -entity <entity_id>")
        return 1

    try:
        from knob.factory import KnobFactory
    except ImportError:
        from factory import KnobFactory

    factory = KnobFactory()
    entity = factory.create_entity(entity_id)
    gui = LightGui(entity)
    gui.show()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
