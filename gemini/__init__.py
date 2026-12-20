"""Knob - a modular entity/provider framework (PC & MicroPython compatible)."""

__version__ = "1.0.0"

try:
    from knob.logging import setup_logger
    from knob.factory import KnobFactory
    from knob.entities.base import EntityHandler
    from knob.providers.base import Provider
    from knob.discovery import discover_plugins
except ImportError:
    from logging import setup_logger
    from factory import KnobFactory
    from entities.base import EntityHandler
    from providers.base import Provider
    from discovery import discover_plugins

logger = setup_logger()

__all__ = [
    "logger",
    "KnobFactory",
    "EntityHandler",
    "Provider",
    "discover_plugins",
]
