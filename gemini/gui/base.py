"""Base GUI protocol for LVGL entity screens (MicroPython)."""


class EntityGui:
    """Base protocol that every entity GUI plugin must implement."""

    GUI_TYPE = None  # Subclasses set e.g. "light", "switch"
    SCREEN_WIDTH = 360
    SCREEN_HEIGHT = 360

    def __init__(self, entity, screen=None):
        self.entity = entity
        self.screen = screen

    def build(self):
        """Construct LVGL widgets on self.screen."""
        raise NotImplementedError

    def show(self):
        """Build (if needed) and load the screen in LVGL."""
        import lvgl as lv
        if self.screen is None:
            self.screen = lv.obj()
        self.build()
        loader = getattr(lv, "screen_load", None) or getattr(lv, "scr_load", None)
        if loader is not None:
            loader(self.screen)
        return self.screen

    def refresh(self):
        """Sync widgets with current entity state."""
        raise NotImplementedError

    def on_rotary(self, delta):
        """Handle rotary encoder ticks (+1/-1 or step delta)."""
        raise NotImplementedError
