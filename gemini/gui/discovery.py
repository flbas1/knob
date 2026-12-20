"""Auto-discover entity GUI plugins by scanning the gui directory."""

try:
    from knob.discovery import discover_plugins
    from knob.gui.base import EntityGui
except ImportError:
    from discovery import discover_plugins
    from gui.base import EntityGui


def _default_dir():
    if "/" in __file__:
        return __file__.rsplit("/", 1)[0] or "."
    return "gui"


def discover_handlers(directory=None):
    """Return a dict mapping GUI_TYPE -> EntityGui subclass."""
    if directory is None:
        directory = _default_dir()
    return discover_plugins(directory, "gui", EntityGui, "GUI_TYPE")
