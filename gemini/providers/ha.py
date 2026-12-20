"""Home Assistant (HA) provider plugin."""

try:
    from knob.providers.base import Provider
except ImportError:
    from providers.base import Provider


class HAProvider(Provider):
    """Home Assistant REST API provider with per-domain service dispatch."""

    PROVIDER_TYPE = "HA"

    def _domain(self, entity_id):
        if "." in entity_id:
            dom = entity_id.split(".", 1)[0]
            return "homeassistant" if dom == "group" else dom
        return "light"

    def _call_service(self, domain, service, payload):
        uri = "%s/api/services/%s/%s" % (self.endpoint, domain, service)
        return self._http_request("POST", uri, payload=payload)

    def _send_switch(self, domain, entity_id, params):
        if "on" not in params:
            return {"ok": True, "skipped": True, "provider": self.PROVIDER_TYPE}
        service = "turn_on" if params["on"] else "turn_off"
        return self._call_service(domain, service, {"entity_id": entity_id})

    def _send_light(self, domain, entity_id, params):
        if params.get("on") is False and len(params) == 1:
            return self._call_service(domain, "turn_off", {"entity_id": entity_id})

        payload = {"entity_id": entity_id}
        if "brightness" in params:
            payload["brightness"] = max(0, min(255, int(round(float(params["brightness"]) * 255))))
        if "hue" in params or "saturation" in params:
            hue = round(float(params.get("hue", 0.0)), 1)
            sat = round(float(params.get("saturation", 1.0)) * 100.0, 1)
            payload["hs_color"] = [hue, sat]
        if "temperature" in params:
            payload["color_temp_kelvin"] = int(round(float(params["temperature"])))

        return self._call_service(domain, "turn_on", payload)

    def _send_climate(self, domain, entity_id, params):
        res = {"ok": True, "skipped": True, "provider": self.PROVIDER_TYPE}
        if "hvac_mode" in params:
            res = self._call_service(
                domain,
                "set_hvac_mode",
                {"entity_id": entity_id, "hvac_mode": params["hvac_mode"]},
            )
        if "target_temp" in params:
            res = self._call_service(
                domain,
                "set_temperature",
                {"entity_id": entity_id, "temperature": params["target_temp"]},
            )
        return res

    def send_sync(self, entity_id, params):
        """Dispatch normalized entity params to the matching Home Assistant domain."""
        params = params or {}
        domain = self._domain(entity_id)
        handlers = {
            "light": self._send_light,
            "homeassistant": self._send_light,
            "switch": self._send_switch,
            "input_boolean": self._send_switch,
            "climate": self._send_climate,
        }
        handler = handlers.get(domain, self._send_switch)
        return handler(domain, entity_id, params)

    def fetch_state(self, entity_id):
        """Fetch current entity state from GET /api/states/<entity_id>."""
        uri = "%s/api/states/%s" % (self.endpoint, entity_id)
        res = self._http_request("GET", uri, payload=None)
        if not isinstance(res, dict) or not res.get("ok"):
            return None
        obj = res.get("data")
        if not isinstance(obj, dict):
            return None

        attrs = obj.get("attributes") or {}
        domain = self._domain(entity_id)
        if domain == "climate":
            mode = obj.get("state") or "off"
            out = {"on": mode != "off", "hvac_mode": mode}
            if attrs.get("temperature") is not None:
                out["target_temp"] = int(round(float(attrs["temperature"])))
            if attrs.get("current_temperature") is not None:
                out["current_temp"] = int(round(float(attrs["current_temperature"])))
            return out

        out = {"on": obj.get("state") == "on"}
        if domain in ("switch", "input_boolean"):
            return out

        bri = attrs.get("brightness")
        if bri is not None:
            out["brightness"] = max(0.0, min(1.0, float(bri) / 255.0))
        hs = attrs.get("hs_color")
        if isinstance(hs, (list, tuple)) and len(hs) >= 2:
            out["hue"] = float(hs[0])
            out["saturation"] = max(0.0, min(1.0, float(hs[1]) / 100.0))
        kelvin = attrs.get("color_temp_kelvin")
        if kelvin is not None:
            out["temperature"] = float(kelvin)
        if attrs.get("color_mode") == "color_temp" or (hs and float(hs[1]) <= 2.0):
            out["saturation"] = 0.0
        return out
