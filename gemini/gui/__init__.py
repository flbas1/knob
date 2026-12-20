"""GUI package - LVGL screens for Knob entities (MicroPython)."""

try:
    from knob.gui.base import EntityGui
    from knob.gui.discovery import discover_handlers
except ImportError:
    from gui.base import EntityGui
    from gui.discovery import discover_handlers

__all__ = ["EntityGui", "discover_handlers"]
