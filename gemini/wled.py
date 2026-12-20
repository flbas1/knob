"""WLED provider plugin."""

try:
    from knob.providers.base import Provider
except ImportError:
    from providers.base import Provider


class WLEDProvider(Provider):
    """WLED proxy provider."""

    PROVIDER_TYPE = "WLED"
