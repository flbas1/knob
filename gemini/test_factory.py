"""Tests for KnobFactory plugin discovery, config loading, and provider switching."""

import io
import json
import os
import tempfile
import urllib.request

from factory import KnobFactory


class _FakeHTTPResponse:
    def __init__(self, status=200, body=b'{"status": "ok"}'):
        self.status = status
        self._buf = io.BytesIO(body)

    def read(self):
        return self._buf.read()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        return False


def test_real_config_and_discovery():
    factory = KnobFactory(config_path="config.yml", secrets_path="secrets.yml")

    assert set(factory.list_areas()) == {"Office", "Bedroom"}
    assert len(factory.list_entities(area="Office")) == 2
    assert len(factory.list_entities(area="Bedroom")) == 1

    assert "light" in factory.entity_classes
    assert "switch" in factory.entity_classes
    assert {"HA", "WLED", "Tasmota"}.issubset(set(factory.provider_classes.keys()))

    office_lights = factory.create_area_entities("Office")
    assert len(office_lights) == 2
    assert office_lights[0].unique_id == "light.officelight"
    assert office_lights[0].provider.PROVIDER_TYPE == "HA"
    assert office_lights[0].capabilities["brightness"] is True
    print("PASS: test_real_config_and_discovery")


def test_provider_switching_ha_wled_tasmota():
    captured = []

    def fake_urlopen(req, timeout=5):
        captured.append({
            "url": req.full_url,
            "method": req.get_method(),
            "auth": req.get_header("Authorization"),
            "body": json.loads(req.data.decode("utf-8")) if req.data else None,
        })
        return _FakeHTTPResponse()

    orig_urlopen = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            secrets_path = os.path.join(tmpdir, "secrets.yml")
            with open(secrets_path, "w") as f:
                f.write(
                    "items:\n"
                    "  - providers:\n"
                    "      - type: \"HA\"\n"
                    "        endpoint: \"http://ha.local:8123\"\n"
                    "        token: \"ha-tok\"\n"
                    "      - type: \"WLED\"\n"
                    "        endpoint: \"http://wled.local:8080\"\n"
                    "        token: \"wled-tok\"\n"
                    "      - type: \"Tasmota\"\n"
                    "        endpoint: \"http://tasmota.local:8081\"\n"
                    "        token: \"tasmota-tok\"\n"
                )

            expected_calls = {
                "HA": [
                    ("http://ha.local:8123/api/services/light/turn_on", "POST", "Bearer ha-tok", {"entity_id": "light.officelight"}),
                    ("http://ha.local:8123/api/services/light/turn_on", "POST", "Bearer ha-tok", {"entity_id": "light.officelight", "brightness": 191}),
                ],
                "WLED": [
                    ("http://wled.local:8080/json/state", "POST", "Bearer wled-tok", {"on": True}),
                    ("http://wled.local:8080/json/state", "POST", "Bearer wled-tok", {"bri": 191}),
                ],
                "Tasmota": [
                    ("http://tasmota.local:8081/cm?cmnd=Power%20On", "GET", "Bearer tasmota-tok", None),
                    ("http://tasmota.local:8081/cm?cmnd=Dimmer%2075", "GET", "Bearer tasmota-tok", None),
                ],
            }

            for provider_name in ("HA", "WLED", "Tasmota"):
                captured.clear()
                cfg_path = os.path.join(tmpdir, "config.yml")
                with open(cfg_path, "w") as f:
                    f.write(
                        "areas:\n"
                        "  Office:\n"
                        "    - entity_id: light.officelight\n"
                        "      type: light\n"
                        "      provider: %s\n" % provider_name
                    )

                factory = KnobFactory(config_path=cfg_path, secrets_path=secrets_path)
                light = factory.create_entity("light.officelight", area="Office")
                assert light.provider.PROVIDER_TYPE == provider_name

                state = light.toggle()
                assert state["on"] is True
                state = light.set_brightness(0.75)
                assert state["brightness"] == 0.75

                assert len(captured) == 2
                for req, exp in zip(captured, expected_calls[provider_name]):
                    exp_url, exp_method, exp_auth, exp_body = exp
                    assert req["url"] == exp_url, "%s: %s != %s" % (provider_name, req["url"], exp_url)
                    assert req["method"] == exp_method
                    assert req["auth"] == exp_auth
                    assert req["body"] == exp_body
    finally:
        urllib.request.urlopen = orig_urlopen

    print("PASS: test_provider_switching_ha_wled_tasmota")


def test_ha_switch_domain_dispatch():
    captured = []

    def fake_urlopen(req, timeout=5):
        captured.append({
            "url": req.full_url,
            "method": req.get_method(),
            "body": json.loads(req.data.decode("utf-8")) if req.data else None,
        })
        return _FakeHTTPResponse()

    orig_urlopen = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            secrets_path = os.path.join(tmpdir, "secrets.yml")
            with open(secrets_path, "w") as f:
                f.write("providers:\n  HA:\n    endpoint: http://ha.local:8123\n    token: tok\n")
            cfg_path = os.path.join(tmpdir, "config.yml")
            with open(cfg_path, "w") as f:
                f.write(
                    "areas:\n"
                    "  Entry:\n"
                    "    - entity_id: switch.doorbell\n"
                    "      type: switch\n"
                    "      provider: HA\n"
                )
            factory = KnobFactory(config_path=cfg_path, secrets_path=secrets_path)
            sw = factory.create_entity("switch.doorbell", area="Entry")
            sw.toggle()
            sw.set_label("Front Door")  # local-only: must NOT trigger turn_on
            sw.set_on(False)

            assert len(captured) == 2
            assert captured[0]["url"] == "http://ha.local:8123/api/services/switch/turn_on"
            assert captured[0]["body"] == {"entity_id": "switch.doorbell"}
            assert captured[1]["url"] == "http://ha.local:8123/api/services/switch/turn_off"
            assert captured[1]["body"] == {"entity_id": "switch.doorbell"}
    finally:
        urllib.request.urlopen = orig_urlopen
    print("PASS: test_ha_switch_domain_dispatch")


def test_ha_climate_domain_dispatch():
    captured = []

    def fake_urlopen(req, timeout=5):
        captured.append({
            "url": req.full_url,
            "method": req.get_method(),
            "body": json.loads(req.data.decode("utf-8")) if req.data else None,
        })
        return _FakeHTTPResponse()

    orig_urlopen = urllib.request.urlopen
    urllib.request.urlopen = fake_urlopen
    try:
        with tempfile.TemporaryDirectory() as tmpdir:
            secrets_path = os.path.join(tmpdir, "secrets.yml")
            with open(secrets_path, "w") as f:
                f.write("providers:\n  HA:\n    endpoint: http://ha.local:8123\n    token: tok\n")
            cfg_path = os.path.join(tmpdir, "config.yml")
            with open(cfg_path, "w") as f:
                f.write(
                    "areas:\n"
                    "  Living:\n"
                    "    - entity_id: climate.living_room\n"
                    "      type: climate\n"
                    "      provider: HA\n"
                )
            factory = KnobFactory(config_path=cfg_path, secrets_path=secrets_path)
            cl = factory.create_entity("climate.living_room", area="Living")
            cl.set_target_temp(74)
            cl.set_hvac_mode("cool")

            assert len(captured) == 2
            assert captured[0]["url"] == "http://ha.local:8123/api/services/climate/set_temperature"
            assert captured[0]["body"] == {"entity_id": "climate.living_room", "temperature": 74}
            assert captured[1]["url"] == "http://ha.local:8123/api/services/climate/set_hvac_mode"
            assert captured[1]["body"] == {"entity_id": "climate.living_room", "hvac_mode": "cool"}
    finally:
        urllib.request.urlopen = orig_urlopen
    print("PASS: test_ha_climate_domain_dispatch")


if __name__ == "__main__":
    test_real_config_and_discovery()
    test_provider_switching_ha_wled_tasmota()
    test_ha_switch_domain_dispatch()
    test_ha_climate_domain_dispatch()
    print("ALL TESTS PASSED")
