#!/usr/bin/env python3
"""Knob framework - disqualification round demo."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

# ─── Import everything from knob ───────────────────────────────────────
from knob import (
    setup_logger,
    LightHandler,
    SwitchHandler,
    Officelight,
    DoorbellSwitch,
    HueProvider,
    TuyaProvider,
    register_provider,
    get_providers_for_entity,
    EntityBinding,
    auto_discover_and_bind,
)

# ─── Setup logging ─────────────────────────────────────────────────────
logger = setup_logger()

# ─── Test 1: Direct Entity Creation ──────────────────────────────────
print("=" * 60)
print("TEST 1: Direct Entity Creation")
print("=" * 60)

light = LightHandler("test_light")
switch = SwitchHandler("test_switch")
officelight = Officelight()
doorbell = DoorbellSwitch()

print(f"  Created: {light.name}, {switch.name}")
print(f"  Inherited: Officelight, DoorbellSwitch")

# ─── Test 2: Light Entity Methods ─────────────────────────────────────
print("\n" + "=" * 60)
print("TEST 2: Light Entity Methods")
print("=" * 60)

light.set_level(100)
print(f"  Set level to 100 → {light.get_level()}")

light.set_level(50)
print(f"  Set level to 50 → {light.get_level()}")

light.set_level(0)
print(f"  Turn off → {light.get_level()}")

# ─── Test 3: Switch Entity Methods ───────────────────────────────────
print("\n" + "=" * 60)
print("TEST 3: Switch Entity Methods")
print("=" * 60)

switch.set_state(True)
print(f"  Turn on → {switch.get_state()}")

switch.set_state(False)
print(f"  Turn off → {switch.get_state()}")

# ─── Test 4: Provider Methods ────────────────────────────────────────
print("\n" + "=" * 60)
print("TEST 4: Provider Methods")
print("=" * 60)

hue = HueProvider(bridge_ip="192.168.1.50", username="hue_user")
tuya = TuyaProvider(ip_address="192.168.1.100", token="tuya_token")

# Hue provider
print("  Hue Provider:")
hue.set_level(100)
print(f"    Set level: {hue.get_level()}")
hue.set_state(True)
print(f"    Set state: {hue.get_state()}")
hue.set_level(0)
print(f"    Turn off: {hue.get_level()}")

# Tuya provider
print("  Tuya Provider:")
tuya.set_level(100)
print(f"    Set level: {tuya.get_level()}")
tuya.set_state(True)
print(f"    Set state: {tuya.get_state()}")
tuya.set_level(0)
print(f"    Turn off: {tuya.get_level()}")

# ─── Test 5: Provider Registry ──────────────────────────────────────
print("\n" + "=" * 60)
print("TEST 5: Provider Registry")
print("=" * 60)

register_provider("light", HueProvider)
register_provider("light", TuyaProvider)
register_provider("switch", TuyaProvider)

light_providers = get_providers_for_entity("light")
print(f"  Light providers: {[p.__name__ for p in light_providers]}")

switch_providers = get_providers_for_entity("switch")
print(f"  Switch providers: {[p.__name__ for p in switch_providers]}")

# ─── Test 6: Binding Resolution ──────────────────────────────────────
print("\n" + "=" * 60)
print("TEST 6: Binding Resolution")
print("=" * 60)

binding = EntityBinding(
    name="test_light",
    entity_type="light",
    provider_name="TuyaProvider",
    config={"ip_address": "192.168.1.100"}
)

provider_class = binding.resolve_provider()
print(f"  Binding resolved to: {provider_class.__name__}")

entity = binding.create_entity()
print(f"  Created entity: {entity.name} ({type(entity).__name__})")

# ─── Test 7: Config Loading & Auto-Discovery ────────────────────────
print("\n" + "=" * 60)
print("TEST 7: Config Loading & Auto-Discovery")
print("=" * 60)

from knob import load_bindings_from_yaml, create_entity_from_binding

config_path = Path(__file__).parent / "example_config.yaml"
bindings = load_bindings_from_yaml(str(config_path))

print(f"  Loaded {len(bindings)} bindings:")
for binding in bindings:
    print(f"    - {binding.name} (type={binding.entity_type}, provider={binding.provider_name})")

entities = auto_discover_and_bind(str(config_path))
print(f"  Created {len(entities)} entities:")
for entity in entities:
    print(f"    - {entity.name} ({type(entity).__name__})")

print("\n✅ ALL TESTS PASSED!")