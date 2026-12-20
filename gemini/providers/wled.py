"""WLED provider plugin."""

try:
    from knob.providers.base import Provider
except ImportError:
    from providers.base import Provider


def _hsv_to_rgb255(h_deg, s, v):
    """Convert H (0..360), S (0..1), V (0..1) to [R, G, B] ints (0..255)."""
    h = (float(h_deg) % 360.0) / 60.0
    i = int(h)
    f = h - i
    p = v * (1.0 - s)
    q = v * (1.0 - s * f)
    t = v * (1.0 - s * (1.0 - f))
    if i == 0:
        r, g, b = v, t, p
    elif i == 1:
        r, g, b = q, v, p
    elif i == 2:
        r, g, b = p, v, t
    elif i == 3:
        r, g, b = p, q, v
    elif i == 4:
        r, g, b = t, p, v
    else:
        r, g, b = v, p, q
    return [int(round(r * 255)), int(round(g * 255)), int(round(b * 255))]


class WLEDProvider(Provider):
    """WLED JSON API provider."""

    PROVIDER_TYPE = "WLED"

    def send_sync(self, entity_id, params):
        """Send state updates to WLED POST /json/state."""
        params = params or {}
        payload = {}
        if "on" in params:
            payload["on"] = bool(params["on"])
        if "brightness" in params:
            payload["bri"] = max(0, min(255, int(round(float(params["brightness"]) * 255))))
        if "hue" in params or "saturation" in params:
            rgb = _hsv_to_rgb255(params.get("hue", 0.0), params.get("saturation", 1.0), 1.0)
            payload["seg"] = [{"col": [rgb]}]
        elif "temperature" in params:
            payload["seg"] = [{"col": [[255, 255, 255]]}]

        uri = "%s/json/state" % self.endpoint
        return self._http_request("POST", uri, payload=payload)

    def fetch_state(self, entity_id):
        """Fetch current WLED state from GET /json/state."""
        uri = "%s/json/state" % self.endpoint
        res = self._http_request("GET", uri, payload=None)
        if not isinstance(res, dict) or not res.get("ok"):
            return None
        obj = res.get("data")
        if not isinstance(obj, dict):
            return None
        out = {}
        if "on" in obj:
            out["on"] = bool(obj["on"])
        if "bri" in obj:
            out["brightness"] = max(0.0, min(1.0, float(obj["bri"]) / 255.0))
        return out
