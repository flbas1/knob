"""Entity protocol - defines the base entity handler (PC & MicroPython compatible)."""


class EntityHandler:
    """Base protocol that every entity handler must implement."""

    ENTITY_TYPE = None  # Subclasses set e.g. "light", "switch"

    def __init__(self, unique_id, provider=None, capabilities=None):
        self.unique_id = unique_id
        self.provider = provider
        self.capabilities = capabilities or {}

    def set_provider(self, provider):
        """Connect a provider instance to this entity."""
        self.provider = provider

    def send_command(self, params):
        """Send an entity parameter dictionary to the connected provider."""
        if self.provider is None:
            return None
        return self.provider.send(self.unique_id, params)

    def get_state(self):
        """Return the current state of this entity."""
        raise NotImplementedError

    def toggle(self):
        """Toggle the entity on/off."""
        raise NotImplementedError
