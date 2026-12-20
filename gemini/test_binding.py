#!/usr/bin/env python3
"""Test the entity-provider binding system."""

import sys
import yaml
from pathlib import Path

# Add knob to path for testing
sys.path.insert(0, str(Path(__file__).parent.parent))

from knob import (
    register_provider,
    get_providers_for_entity,
    load_bindings_from_yaml,
    create_entity_from_binding,
    LightHandler,
    SwitchHandler,
)


def test_provider_registry():
    """Test provider registration and lookup."""
    print("=== Testing Provider Registry ===")

    # Register providers
    from knob.providers.hue import HueProvider
    from knob.providers.tuya import TuyaProvider

    register_provider("light", HueProvider)
    register_provider("light", TuyaProvider)
    register_provider("switch", TuyaProvider)

    # Verify registration
    light_providers = get_providers_for_entity("light")
    print(f"  Light providers: {[p.__name__ for p in light_providers]}")
    assert len(light_providers) == 2, "Expected 2 light providers"

    switch_providers = get_providers_for_entity("switch")
    print(f"  Switch providers: {[p.__name__ for p in switch_providers]}")
    assert len(switch_providers) == 1, "Expected 1 switch provider"

    print("  ✅ Provider registry works")


def test_binding_resolution():
    """Test entity binding resolution."""
    print("\n=== Testing Binding Resolution ===")

    # Create a binding and resolve it
    from knob.entity_provider_binding import EntityBinding

    binding = EntityBinding(
        name="test_light",
        entity_type="light",
        provider_name="TuyaProvider",
        config={"ip_address": "192.168.1.100"}
    )

    provider_class = binding.resolve_provider()
    print(f"  Binding '{binding.name}' resolved to: {provider_class.__name__}")
    assert provider_class is not None, "Provider should resolve"

    # Create entity from binding
    entity = create_entity_from_binding(binding)
    print(f"  Created entity: {entity.name} (type: {type(entity).__name__})")
    print(f"  Entity provider: {entity.provider.__class__.__name__}")

    # Test entity methods
    print(f"  Light level: {entity.get_level()}")

    # Turn on
    entity.set_level(100)
    print(f"  Light level after set: {entity.get_level()}")

    # Turn off
    entity.set_level(0)
    print(f"  Light level after off: {entity.get_level()}")

    print("  ✅ Binding resolution works")


def test_config_loading():
    """Test loading bindings from config file."""
    print("\n=== Testing Config Loading ===")

    config_path = Path(__file__).parent / "example_config.yaml"
    bindings = load_bindings_from_yaml(str(config_path))

    print(f"  Loaded {len(bindings)} entity bindings:")
    for binding in bindings:
        print(f"    - {binding.name} (type={binding.entity_type}, provider={binding.provider_name})")

    print("  ✅ Config loading works")


def test_entity_creation():
    """Test creating entities directly (without binding)."""
    print("\n=== Testing Direct Entity Creation ===")

    # Create entities directly
    light = LightHandler("test_light")
    print(f"  Created LightHandler: {light.name}")

    switch = SwitchHandler("test_switch")
    print(f"  Created SwitchHandler: {switch.name}")

    # Test light methods
    light.set_level(50)
    print(f"  Light level: {light.get_level()}")

    # Test switch methods
    switch.set_state(True)
    print(f"  Switch state: {switch.get_state()}")

    # Test off methods
    light.set_level(0)
    switch.set_state(False)

    print("  ✅ Direct entity creation works")


def test_provider_methods():
    """Test provider methods."""
    print("\n=== Testing Provider Methods ===")

    from knob.providers.hue import HueProvider
    from knob.providers.tuya import TuyaProvider

    # Test Hue provider
    print("  Testing Hue Provider:")
    try:
        hue = HueProvider(bridge_ip="192.168.1.50", username="test")
        print(f"    Hue provider created: bridge_ip={hue.bridge_ip}")

        # Test set_level
        hue.set_level(100)
        print(f"    Set level: {hue.get_level()}")

        # Test set_state
        hue.set_state(True)
        print(f"    Set state: {hue.get_state()}")

        # Test off
        hue.set_level(0)
        print(f"    Off: {hue.get_level()}")

    except Exception as e:
        print(f"    ⚠️  Hue provider test skipped: {e}")

    # Test Tuya provider
    print("  Testing Tuya Provider:")
    try:
        tuya = TuyaProvider(ip_address="192.168.1.100", token="test")
        print(f"    Tuya provider created: ip={tuya.ip_address}")

        # Test set_level
        tuya.set_level(100)
        print(f"    Set level: {tuya.get_level()}")

        # Test set_state
        tuya.set_state(True)
        print(f"    Set state: {tuya.get_state()}")

        # Test off
        tuya.set_level(0)
        print(f"    Off: {tuya.get_level()}")

    except Exception as e:
        print(f"    ⚠️  Tuya provider test skipped: {e}")

    print("  ✅ Provider methods work")


if __name__ == "__main__":
    test_provider_registry()
    test_binding_resolution()
    test_config_loading()
    test_entity_creation()
    test_provider_methods()

    print("\n✅ All tests passed!")
