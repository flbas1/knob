"""Auto-discover provider handlers by scanning the providers directory."""

try:
    from knob.discovery import discover_plugins
    from knob.providers.base import Provider
except ImportError:
    from discovery import discover_plugins
    from providers.base import Provider


def _default_dir():
    if "/" in __file__:
        return __file__.rsplit("/", 1)[0] or "."
    return "providers"


def discover_handlers(directory=None):
    """Return a dict mapping PROVIDER_TYPE -> Provider subclass."""
    if directory is None:
        directory = _default_dir()
    return discover_plugins(directory, "providers", Provider, "PROVIDER_TYPE")
