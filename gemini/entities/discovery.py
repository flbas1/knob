"""Auto-discover entity handlers by scanning the entities directory."""

try:
    from knob.discovery import discover_plugins
    from knob.entities.base import EntityHandler
except ImportError:
    from discovery import discover_plugins
    from entities.base import EntityHandler


def _default_dir():
    if "/" in __file__:
        return __file__.rsplit("/", 1)[0] or "."
    return "entities"


def discover_handlers(directory=None):
    """Return a dict mapping ENTITY_TYPE -> EntityHandler subclass."""
    if directory is None:
        directory = _default_dir()
    return discover_plugins(directory, "entities", EntityHandler, "ENTITY_TYPE")
