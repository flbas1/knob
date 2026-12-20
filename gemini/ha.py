"""Home Assistant (HA) provider plugin."""

try:
    from knob.providers.base import Provider
except ImportError:
    from providers.base import Provider


class HAProvider(Provider):
    """Home Assistant proxy provider."""

    PROVIDER_TYPE = "HA"
