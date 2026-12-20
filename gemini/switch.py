"""Switch entity handler with on/off state (PC & MicroPython)."""

try:
    from knob.entities.base import EntityHandler
except ImportError:
    from entities.base import EntityHandler


class SwitchHandler(EntityHandler):
    """Switch entity handler with on/off state."""

    ENTITY_TYPE = "switch"

    def __init__(self, unique_id, provider=None, capabilities=None):
        super().__init__(unique_id, provider=provider, capabilities=capabilities)

        self._state = {
            "on": False,
            "label": None,
        }

    def get_state(self):
        """Return a copy of the current state of this switch."""
        return dict(self._state)

    def _apply_and_send(self, updates):
        """Update local state and forward the parameter dictionary to the provider."""
        self._state.update(updates)
        self.send_command(updates)
        return self.get_state()

    def toggle(self):
        """Toggle the switch on/off."""
        return self._apply_and_send({"on": not self._state["on"]})

    def set_on(self, value):
        """Set the switch to on or off."""
        return self._apply_and_send({"on": bool(value)})

    def set_label(self, label):
        """Set the label of the switch."""
        return self._apply_and_send({"label": label})
