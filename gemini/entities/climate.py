"""Climate entity handler with target/current temperature and HVAC mode (PC & MicroPython)."""

try:
    from knob.entities.base import EntityHandler
except ImportError:
    from entities.base import EntityHandler


class ClimateHandler(EntityHandler):
    """Climate/thermostat entity handler."""

    ENTITY_TYPE = "climate"
    DEFAULT_ICON = "mdi:thermometer"
    MIN_TEMP = 60
    MAX_TEMP = 80

    def __init__(self, unique_id, provider=None, capabilities=None):
        super().__init__(unique_id, provider=provider, capabilities=capabilities)
        self._last_active_mode = "heat"
        self._state = {
            "on": True,
            "hvac_mode": "heat",
            "target_temp": 70,
            "current_temp": 70,
        }

    def get_icon_name(self):
        """Return provider override if set, else mdi:thermometer."""
        if self.provider is not None and hasattr(self.provider, "get_icon_override"):
            override = self.provider.get_icon_override(self)
            if override:
                return override
        return self.DEFAULT_ICON

    def get_state(self):
        """Return a copy of the current climate state."""
        return dict(self._state)

    def refresh_from_provider(self):
        """Pull live state from the connected provider if supported."""
        if self.provider is None or not hasattr(self.provider, "fetch_state"):
            return self.get_state()
        live = self.provider.fetch_state(self.unique_id)
        if isinstance(live, dict):
            self._state.update(live)
            mode = self._state.get("hvac_mode")
            if mode and mode != "off":
                self._last_active_mode = mode
        return self.get_state()

    def _apply_and_send(self, updates):
        self._state.update(updates)
        self.send_command(updates)
        return self.get_state()

    def set_target_temp(self, temp):
        """Set target temperature (clamped to MIN_TEMP..MAX_TEMP)."""
        val = max(self.MIN_TEMP, min(self.MAX_TEMP, int(round(float(temp)))))
        return self._apply_and_send({"target_temp": val})

    def set_hvac_mode(self, mode):
        """Set HVAC mode (e.g. 'heat', 'cool', 'heat_cool', 'off')."""
        mode = str(mode)
        if mode != "off":
            self._last_active_mode = mode
        return self._apply_and_send({"hvac_mode": mode, "on": mode != "off"})

    def toggle(self):
        """Toggle between 'off' and the last active HVAC mode."""
        if self._state.get("on", False):
            return self.set_hvac_mode("off")
        return self.set_hvac_mode(self._last_active_mode)
