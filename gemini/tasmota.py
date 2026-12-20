"""Tasmota provider plugin."""

try:
    from knob.providers.base import Provider
except ImportError:
    from providers.base import Provider


class TasmotaProvider(Provider):
    """Tasmota proxy provider."""

    PROVIDER_TYPE = "Tasmota"
