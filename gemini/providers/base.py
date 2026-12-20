"""Provider protocol - defines the base provider (PC & MicroPython compatible)."""

try:
    import urequests as _urequests
except ImportError:
    _urequests = None

try:
    import urllib.request as _urllib_request
    import urllib.parse as _urllib_parse
    import urllib.error as _urllib_error
except ImportError:
    _urllib_request = None
    _urllib_parse = None
    _urllib_error = None

try:
    import ujson as json
except ImportError:
    import json

try:
    import socket as _socket
except ImportError:
    _socket = None

try:
    import time as _time
except ImportError:
    _time = None

try:
    import _thread
except ImportError:
    _thread = None


def _url_encode_value(val):
    """Minimal URL encoding compatible with both CPython and MicroPython."""
    if isinstance(val, bool):
        s = "1" if val else "0"
    else:
        s = str(val)
    if _urllib_parse is not None:
        return _urllib_parse.quote(s, safe="")
    out = []
    for ch in s:
        if ch.isalnum() or ch in "-_.~":
            out.append(ch)
        else:
            out.append("%%%02X" % ord(ch))
    return "".join(out)


class Provider:
    """Base protocol that every provider must implement."""

    PROVIDER_TYPE = None  # Subclasses set e.g. "HA", "WLED", "Tasmota"
    ICON_OVERRIDE = None  # Optional MDI icon name override (e.g. "mdi:lightstrip")
    ICON_OVERRIDES = {}   # Optional per-entity-type overrides: {"light": "mdi:lightstrip"}

    def __init__(self, config=None):
        self.config = config or {}
        self.endpoint = (self.config.get("endpoint") or "").rstrip("/")
        self.token = self.config.get("token") or ""
        self._worker_running = False
        self._worker_lock = _thread.allocate_lock() if _thread is not None else None
        self._pending = {}       # entity_id -> merged params dict
        self._last_sent_ms = 0
        self.last_error = None

    def start_worker(self):
        """Start a background thread to coalesce and send HTTP commands without blocking LVGL."""
        if self._worker_running or _thread is None:
            return
        self._worker_running = True
        try:
            _thread.stack_size(16 * 1024)
        except Exception:
            pass
        _thread.start_new_thread(self._worker_loop, ())

    def stop_worker(self):
        """Stop the background sender thread."""
        self._worker_running = False

    def _now_ms(self):
        if _time is None:
            return 0
        if hasattr(_time, "ticks_ms"):
            return _time.ticks_ms()
        return int(_time.monotonic() * 1000)

    def _ticks_diff(self, a, b):
        if _time is not None and hasattr(_time, "ticks_diff"):
            return _time.ticks_diff(a, b)
        return a - b

    def _sleep_ms(self, ms):
        if _time is None:
            return
        if hasattr(_time, "sleep_ms"):
            _time.sleep_ms(ms)
        else:
            _time.sleep(ms / 1000.0)

    def _worker_loop(self):
        while self._worker_running:
            try:
                now = self._now_ms()
                batch = None
                if self._ticks_diff(now, self._last_sent_ms) >= 150:
                    with self._worker_lock:
                        if self._pending:
                            batch = self._pending
                            self._pending = {}
                if batch:
                    self._last_sent_ms = now
                    for entity_id, params in batch.items():
                        res = self.send_sync(entity_id, params)
                        if isinstance(res, dict) and not res.get("ok"):
                            self.last_error = res.get("error") or ("HTTP %s" % res.get("status"))
                        else:
                            self.last_error = None
            except Exception as exc:
                self.last_error = str(exc)
            self._sleep_ms(30)

    def _headers(self):
        """Build HTTP headers including auth token when configured."""
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        return headers

    def build_request_uri(self, entity_id, params):
        """Build the request URI from entity_id and the entity's parameter dict.

        Example: <endpoint>/api/states/<entity_id>?on=1&brightness=0.5
        """
        base = "%s/api/states/%s" % (self.endpoint, _url_encode_value(entity_id))
        if not params:
            return base
        parts = []
        for k in sorted(params.keys()):
            v = params[k]
            if v is not None:
                parts.append("%s=%s" % (_url_encode_value(k), _url_encode_value(v)))
        if not parts:
            return base
        return base + "?" + "&".join(parts)

    def send(self, entity_id, params):
        """Send params to the provider (queued in background if worker is running)."""
        if self._worker_running and self._worker_lock is not None:
            with self._worker_lock:
                cur = self._pending.get(entity_id)
                if cur is None:
                    self._pending[entity_id] = dict(params or {})
                else:
                    cur.update(params or {})
            return {"ok": True, "queued": True, "provider": self.PROVIDER_TYPE}
        return self.send_sync(entity_id, params)

    def send_sync(self, entity_id, params):
        """Build the request URI from params and send it synchronously."""
        uri = self.build_request_uri(entity_id, params)
        return self._http_request("POST", uri, payload=params)

    def fetch_state(self, entity_id):
        """Fetch current entity state dict from provider (override in subclasses)."""
        return None

    def _socket_request(self, method, uri, body, headers, timeout=5):
        """Minimal HTTP/1.1 client over raw sockets (MicroPython fallback)."""
        if _socket is None:
            raise RuntimeError("No socket module available")
        if not uri.startswith("http://"):
            return {"ok": False, "status": 0, "uri": uri, "error": "HTTPS requires urequests"}
        rest = uri[7:]
        slash = rest.find("/")
        host_port = rest if slash < 0 else rest[:slash]
        path = "/" if slash < 0 else rest[slash:]
        if ":" in host_port:
            host, port_s = host_port.split(":", 1)
            port = int(port_s)
        else:
            host, port = host_port, 80

        lines = [
            "%s %s HTTP/1.1" % (method, path),
            "Host: %s:%d" % (host, port),
            "Connection: close",
        ]
        for k, v in headers.items():
            lines.append("%s: %s" % (k, v))
        data = body.encode("utf-8") if body is not None else b""
        if body is not None:
            lines.append("Content-Length: %d" % len(data))
        head = ("\r\n".join(lines) + "\r\n\r\n").encode("utf-8")

        sock = None
        try:
            addr = _socket.getaddrinfo(host, port)[0][-1]
            sock = _socket.socket()
            sock.settimeout(timeout)
            sock.connect(addr)
            sock.sendall(head + data)
            chunks = []
            while True:
                part = sock.recv(1024)
                if not part:
                    break
                chunks.append(part)
            raw = b"".join(chunks)
        except Exception as e:
            return {"ok": False, "status": 0, "uri": uri, "error": str(e)}
        finally:
            if sock is not None:
                sock.close()

        sep = raw.find(b"\r\n\r\n")
        if sep < 0:
            return {"ok": False, "status": 0, "uri": uri, "error": "bad HTTP response"}
        head_lines = raw[:sep].decode("utf-8", "ignore").split("\r\n")
        status = int(head_lines[0].split(" ", 2)[1])
        text = raw[sep + 4:].decode("utf-8", "ignore")
        return self._parse_response(status, text, uri)

    def _http_request(self, method, uri, payload=None):
        """Execute an HTTP request on either MicroPython (urequests/socket) or CPython (urllib)."""
        headers = self._headers()
        body = json.dumps(payload) if payload is not None else None

        if _urequests is not None:
            try:
                try:
                    resp = _urequests.request(method, uri, data=body, headers=headers, timeout=5)
                except TypeError:
                    resp = _urequests.request(method, uri, data=body, headers=headers)
                try:
                    status = resp.status_code
                    text = resp.text
                finally:
                    resp.close()
                return self._parse_response(status, text, uri)
            except Exception as e:
                return {"ok": False, "status": 0, "uri": uri, "error": str(e)}

        if _urllib_request is not None:
            data = body.encode("utf-8") if body is not None else None
            req = _urllib_request.Request(uri, data=data, headers=headers, method=method)
            try:
                with _urllib_request.urlopen(req, timeout=5) as resp:
                    status = resp.status
                    text = resp.read().decode("utf-8")
                return self._parse_response(status, text, uri)
            except _urllib_error.HTTPError as e:
                return {"ok": False, "status": e.code, "uri": uri, "error": str(e)}
            except Exception as e:
                return {"ok": False, "status": 0, "uri": uri, "error": str(e)}

        if _socket is not None:
            return self._socket_request(method, uri, body, headers)

        raise RuntimeError("No HTTP client available (neither urequests, urllib.request, nor socket)")

    def _parse_response(self, status, text, uri):
        """Parse JSON response body if possible, returning a uniform result dict."""
        data = None
        if text:
            try:
                data = json.loads(text)
            except Exception:
                data = text
        return {
            "ok": 200 <= status < 300,
            "status": status,
            "uri": uri,
            "provider": self.PROVIDER_TYPE,
            "data": data,
        }

    def get_icon_override(self, entity):
        """Return an optional MDI icon name override for entity, or None."""
        entity_type = getattr(entity, "ENTITY_TYPE", None)
        if entity_type and entity_type in self.ICON_OVERRIDES:
            return self.ICON_OVERRIDES[entity_type]
        return self.ICON_OVERRIDE

    def get_status(self):
        """Return the current status of the provider."""
        return {"provider": self.PROVIDER_TYPE, "endpoint": self.endpoint}

    def get_entities(self):
        """Return the entities that this provider controls."""
        return {}
