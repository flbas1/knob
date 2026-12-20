"""Tasmota provider plugin."""

try:
    from knob.providers.base import Provider, _url_encode_value
except ImportError:
    from providers.base import Provider, _url_encode_value


class TasmotaProvider(Provider):
    """Tasmota HTTP command provider."""

    PROVIDER_TYPE = "Tasmota"

    def send_sync(self, entity_id, params):
        """Send Tasmota /cm?cmnd=... command."""
        params = params or {}
        cmds = []
        if "on" in params:
            cmds.append("Power %s" % ("On" if params["on"] else "Off"))
        if "brightness" in params:
            cmds.append("Dimmer %d" % max(0, min(100, int(round(float(params["brightness"]) * 100)))))
        if "hue" in params or "saturation" in params:
            h = int(round(float(params.get("hue", 0.0)))) % 360
            s = int(round(float(params.get("saturation", 1.0)) * 100))
            cmds.append("HSBColor %d,%d,100" % (h, s))
        elif "temperature" in params:
            cmds.append("Color 255,255,255")

        cmnd_str = ("Backlog " + "; ".join(cmds)) if len(cmds) > 1 else (cmds[0] if cmds else "Status 11")
        uri = "%s/cm?cmnd=%s" % (self.endpoint, _url_encode_value(cmnd_str))
        return self._http_request("GET", uri, payload=None)
