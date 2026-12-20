"""Plugin Factory for Knob (PC & MicroPython compatible).

Reads config.yml + secrets.yml, auto-discovers entity and provider plugins
with zero manual registration, and wires entities to their providers.
"""

try:
    from knob.config_loader import (
        extract_provider_secrets,
        load_data_file,
        normalize_config,
    )
    from knob.entities.discovery import discover_handlers as discover_entities
    from knob.providers.discovery import discover_handlers as discover_providers
except ImportError:
    from config_loader import (
        extract_provider_secrets,
        load_data_file,
        normalize_config,
    )
    from entities.discovery import discover_handlers as discover_entities
    from providers.discovery import discover_handlers as discover_providers


class KnobFactory:
    """Auto-discovering factory that binds config entities to provider plugins."""

    def __init__(
        self,
        config_path="config.yml",
        secrets_path="secrets.yml",
        entities_dir=None,
        providers_dir=None,
    ):
        self.config_path = config_path
        self.secrets_path = secrets_path
        self.entities_dir = entities_dir
        self.providers_dir = providers_dir

        self.config = {"areas": {}}
        self.secrets = {}
        self.entity_classes = {}
        self.provider_classes = {}
        self._provider_instances = {}

        self.reload()

    def reload(self):
        """Reload config, secrets, and re-scan entity/provider plugin directories."""
        raw_cfg = load_data_file(self.config_path)
        self.config = normalize_config(raw_cfg)

        raw_sec = load_data_file(self.secrets_path)
        self.secrets = extract_provider_secrets(raw_sec)

        self.entity_classes = discover_entities(self.entities_dir)
        self.provider_classes = discover_providers(self.providers_dir)
        self._provider_instances = {}

    def list_areas(self):
        """Return configured area/room names."""
        return list(self.config.get("areas", {}).keys())

    def list_apps(self):
        """Return configured top-level app/action entries."""
        return list(self.config.get("apps", []))

    def list_entities(self, area=None):
        """Return entity config dicts for an area, or across all areas if area is None."""
        areas = self.config.get("areas", {})
        if area is not None:
            return list(areas.get(area, []))
        result = []
        for entries in areas.values():
            result.extend(entries)
        return result

    def _find_entity_config(self, entity_id, area=None):
        """Locate the config entry for entity_id (optionally scoped to area)."""
        for entry in self.list_entities(area=area):
            if entry.get("entity_id") == entity_id:
                return entry
        raise KeyError("Entity '%s' not found in config (area=%s)" % (entity_id, area))

    def get_provider(self, provider_type):
        """Return a cached provider instance for provider_type, instantiating on first use."""
        if provider_type in self._provider_instances:
            return self._provider_instances[provider_type]

        provider_cls = self.provider_classes.get(provider_type)
        if provider_cls is None:
            raise KeyError(
                "Provider plugin '%s' not found. Discovered: %s"
                % (provider_type, list(self.provider_classes.keys()))
            )

        provider_cfg = self.secrets.get(provider_type, {})
        instance = provider_cls(provider_cfg)
        self._provider_instances[provider_type] = instance
        return instance

    def create_entity(self, entity_id, area=None):
        """Create an EntityHandler for entity_id and connect it to its Provider."""
        entry = self._find_entity_config(entity_id, area=area)
        entity_type = entry.get("type")
        provider_type = entry.get("provider")

        entity_cls = self.entity_classes.get(entity_type)
        if entity_cls is None:
            raise KeyError(
                "Entity plugin '%s' not found. Discovered: %s"
                % (entity_type, list(self.entity_classes.keys()))
            )

        provider = self.get_provider(provider_type) if provider_type else None
        return entity_cls(
            unique_id=entity_id,
            provider=provider,
            capabilities=entry.get("capabilities"),
        )

    def create_area_entities(self, area):
        """Create and connect all entities configured for the given area."""
        return [
            self.create_entity(entry["entity_id"], area=area)
            for entry in self.list_entities(area=area)
            if "entity_id" in entry
        ]
