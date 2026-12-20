"""Entity-Provider Binding System for Knob.

This module implements a configuration-driven binding between entities
and providers, allowing you to define what an entity IS (type/capabilities)
separately from how it's controlled (provider implementation).

Example:
    # config.yaml
    entities:
      - name: "officelight"
        type: "light"
        provider: "tuya"

    # runlight.py defines what officelight IS (capabilities)
    from knob import LightHandler
    
    class Officelight(LightHandler):
        def __init__(self):
            super().__init__("officelight")
    
    # Provider binding is determined at runtime from config

The pattern used here:
- Strategy Pattern: Different providers control entities differently
- Registry Pattern: Providers registered by type for lookup
"""

from typing import Dict, List, Optional, Type, Any
import logging
import yaml
import json

from pathlib import Path

logger = logging.getLogger(__name__)


class ProviderRegistry:
    """Registry for provider implementations, indexed by entity type."""

    def __init__(self):
        self._providers: Dict[str, List[Type]] = {}

    def register(self, entity_type: str, provider_class: Type) -> None:
        """Register a provider for an entity type."""
        if entity_type not in self._providers:
            self._providers[entity_type] = []
        self._providers[entity_type].append(provider_class)

    def get_providers(self, entity_type: str) -> List[Type]:
        """Get all registered providers for an entity type."""
        return self._providers.get(entity_type, [])

    def get_provider_by_name(self, entity_type: str, provider_name: str) -> Optional[Type]:
        """Get a specific provider by name for an entity type."""
        for provider_class in self._providers.get(entity_type, []):
            if provider_class.__name__.lower() == provider_name.lower():
                return provider_class
        return None

    def list_registered(self) -> Dict[str, List[str]]:
        """List all registered providers by entity type."""
        return {
            etype: [p.__name__ for p in providers]
            for etype, providers in self._providers.items()
        }


# Global registry instance
_provider_registry = ProviderRegistry()


def register_provider(entity_type: str, provider_class: Type) -> None:
    """Register a provider class for an entity type."""
    _provider_registry.register(entity_type, provider_class)


def get_providers_for_entity(entity_type: str) -> List[Type]:
    """Get all providers registered for an entity type."""
    return _provider_registry.get_providers(entity_type)


class EntityBinding:
    """Represents a binding between an entity and its provider."""

    def __init__(self, name: str, entity_type: str, provider_name: str,
                 config: Optional[Dict] = None):
        self.name = name
        self.entity_type = entity_type
        self.provider_name = provider_name
        self.config = config or {}

    def resolve_provider(self) -> Optional[Type]:
        """Resolve the provider class from the registry."""
        return _provider_registry.get_provider_by_name(
            self.entity_type, self.provider_name
        )

    def to_dict(self) -> Dict:
        """Serialize binding to dictionary."""
        return {
            "name": self.name,
            "entity_type": self.entity_type,
            "provider_name": self.provider_name,
            "config": self.config,
        }


def load_bindings_from_yaml(config_path: str) -> List[EntityBinding]:
    """Load entity-provider bindings from a YAML config file."""
    with open(config_path, 'r') as f:
        data = yaml.safe_load(f)

    bindings = []
    for entity_config in data.get("entities", []):
        binding = EntityBinding(
            name=entity_config["name"],
            entity_type=entity_config.get("type", "light"),
            provider_name=entity_config.get("provider", "hue"),
            config=entity_config.get("config", {})
        )
        bindings.append(binding)

    return bindings


def load_bindings_from_json(config_path: str) -> List[EntityBinding]:
    """Load entity-provider bindings from a JSON config file."""
    with open(config_path, 'r') as f:
        data = json.load(f)

    bindings = []
    for entity_config in data.get("entities", []):
        binding = EntityBinding(
            name=entity_config["name"],
            entity_type=entity_config.get("type", "light"),
            provider_name=entity_config.get("provider", "hue"),
            config=entity_config.get("config", {})
        )
        bindings.append(binding)

    return bindings


def create_entity_from_binding(binding: EntityBinding, **kwargs) -> Any:
    """Create an entity instance bound to its provider."""

    # Resolve the provider class
    provider_class = binding.resolve_provider()
    if not provider_class:
        raise ValueError(
            f"No provider '{binding.provider_name}' registered "
            f"for entity type '{binding.entity_type}'"
        )

    # Create the provider instance (with config)
    provider = provider_class(**binding.config, **kwargs)

    # Map entity type to handler class
    handler_classes = {
        "light": __import__("knob.entities.light", fromlist=["LightHandler"]).LightHandler,
        "switch": __import__("knob.entities.switch", fromlist=["SwitchHandler"]).SwitchHandler,
    }

    handler_class = handler_classes.get(binding.entity_type)
    if not handler_class:
        raise ValueError(f"Unknown entity type: {binding.entity_type}")

    # Create entity with provider
    entity = handler_class(binding.name, **kwargs)
    entity.set_provider(provider)

    return entity


def auto_discover_and_bind(config_path: str = "config.yaml") -> List[Any]:
    """Auto-discover entities and bind them to providers from config."""
    bindings = load_bindings_from_yaml(config_path)

    entities = []
    for binding in bindings:
        try:
            entity = create_entity_from_binding(binding)
            logger.info(f"✅ Bound entity '{binding.name}' to provider "
                       f"'{binding.provider_name}'")
            entities.append(entity)
        except Exception as e:
            logger.error(f"❌ Failed to bind entity '{binding.name}': {e}")

    return entities


# Public API
__all__ = [
    "EntityBinding",
    "ProviderRegistry",
    "register_provider",
    "get_providers_for_entity",
    "load_bindings_from_yaml",
    "load_bindings_from_json",
    "create_entity_from_binding",
    "auto_discover_and_bind",
]
