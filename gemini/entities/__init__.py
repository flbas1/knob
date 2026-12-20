"""Entities package - abstracts device capabilities."""

try:
    from knob.entities.base import EntityHandler
    from knob.entities.discovery import discover_handlers
except ImportError:
    from entities.base import EntityHandler
    from entities.discovery import discover_handlers

__all__ = ["EntityHandler", "discover_handlers"]
