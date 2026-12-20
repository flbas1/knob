"""Light entity handler with RGB, dimming, and scene support (PC & MicroPython)."""

try:
    from knob.entities.base import EntityHandler
except ImportError:
    from entities.base import EntityHandler


class LightHandler(EntityHandler):
    """Light entity handler with RGB color, dimming, and scenes."""

    ENTITY_TYPE = "light"
    DEFAULT_ICON = "mdi:lightbulb"
    DEFAULT_GROUP_ICON = "mdi:lightbulb-group"

    def __init__(self, unique_id, provider=None, capabilities=None):
        super().__init__(unique_id, provider=provider, capabilities=capabilities)

        self._state = {
            "on": False,
            "brightness": 0.5,
            "hue": 60.0,
            "saturation": 1.0,
            "temperature": 4000,
            "scene": None,
        }
        self._scenes = {}

    def get_icon_name(self):
        """Return provider override if set, else mdi:lightbulb-group or mdi:lightbulb."""
        if self.provider is not None and hasattr(self.provider, "get_icon_override"):
            override = self.provider.get_icon_override(self)
            if override:
                return override
        if str(self.unique_id).startswith("group"):
            return self.DEFAULT_GROUP_ICON
        return self.DEFAULT_ICON

    def get_state(self):
        """Return a copy of the current state of this light."""
        return dict(self._state)

    def refresh_from_provider(self):
        """Pull live state from the connected provider if supported."""
        if self.provider is None or not hasattr(self.provider, "fetch_state"):
            return self.get_state()
        live = self.provider.fetch_state(self.unique_id)
        if isinstance(live, dict):
            self._state.update(live)
        return self.get_state()

    def _apply_and_send(self, updates):
        """Update local state and forward the parameter dictionary to the provider."""
        self._state.update(updates)
        self.send_command(updates)
        return self.get_state()

    def toggle(self):
        """Toggle the light on/off."""
        return self._apply_and_send({"on": not self._state["on"]})

    def set_on(self, value):
        """Explicitly turn the light on or off."""
        return self._apply_and_send({"on": bool(value)})

    def set_brightness(self, value):
        """Set brightness (0.0-1.0)."""
        value = max(0.0, min(1.0, float(value)))
        return self._apply_and_send({"brightness": value})

    def set_color(self, hue, saturation=1.0):
        """Set color in HSV space."""
        hue = max(0.0, min(360.0, float(hue)))
        saturation = max(0.0, min(1.0, float(saturation)))
        return self._apply_and_send({"hue": hue, "saturation": saturation})

    def set_temperature(self, kelvin):
        """Set color temperature in Kelvin (2000-7000)."""
        kelvin = max(2000.0, min(7000.0, float(kelvin)))
        return self._apply_and_send({"temperature": kelvin})

    def set_white(self, kelvin=6535):
        """Switch RGBW light to pure white via color_temp_kelvin (default 6535K)."""
        kelvin = max(2000.0, min(7000.0, float(kelvin)))
        self._state.update({"hue": 54.768, "saturation": 0.0, "temperature": kelvin})
        self.send_command({"temperature": kelvin})
        return self.get_state()

    def create_scene(self, name, state_dict):
        """Store a named scene."""
        self._scenes[name] = dict(state_dict)

    def load_scene(self, name):
        """Load a previously saved scene by name."""
        if name not in self._scenes:
            raise KeyError("Scene '%s' does not exist." % name)
        return self._apply_and_send(dict(self._scenes[name]))

    def list_scenes(self):
        """Return the names of all saved scenes."""
        return list(self._scenes.keys())
