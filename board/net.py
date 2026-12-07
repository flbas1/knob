"""Shared plumbing for the media backends: a tiny HTTP client and a worker thread.

All network I/O happens in the worker thread so the UI never blocks. The UI calls the
public methods (play_pause, set_volume, ...), which only queue work, and reads
snapshot() for the latest state. Backends (ma.py, ha.py) implement three hooks:
target_id(), poll() and execute().
"""
import json
import socket
import time
import _thread

HTTP_TIMEOUT_S = 6
MAX_RESPONSE = 262144


class NetError(Exception):
    pass


def _dechunk(body):
    out = []
    i = 0
    while True:
        j = body.find(b"\r\n", i)
        if j < 0:
            break
        size = int(body[i:j].split(b";")[0].decode(), 16)
        if size == 0:
            break
        out.append(body[j + 2:j + 2 + size])
        i = j + 2 + size + 2
    return b"".join(out)


def http(host, port, method, path, token, payload=None, timeout=HTTP_TIMEOUT_S):
    """One HTTP/1.1 request. Returns (status, headers, body); header names are lower-case."""
    data = b"" if payload is None else json.dumps(payload).encode()
    lines = [
        "%s %s HTTP/1.1" % (method, path),
        "Host: %s:%d" % (host, port),
        "Authorization: Bearer %s" % token,
        "Connection: close",
    ]
    if payload is not None:
        lines.append("Content-Type: application/json")
        lines.append("Content-Length: %d" % len(data))
    head = ("\r\n".join(lines) + "\r\n\r\n").encode()
    s = None
    try:
        addr = socket.getaddrinfo(host, port)[0][-1]
        s = socket.socket()
        s.settimeout(timeout)
        s.connect(addr)
        s.sendall(head + data)
        chunks = []
        total = 0
        while True:
            part = s.recv(1460)
            if not part:
                break
            chunks.append(part)
            total += len(part)
            if total > MAX_RESPONSE:
                raise NetError("response too large")
        raw = b"".join(chunks)
    except OSError as e:
        raise NetError("network: %s" % e)
    finally:
        if s is not None:
            s.close()
    sep = raw.find(b"\r\n\r\n")
    if sep < 0:
        raise NetError("bad HTTP response")
    head_lines = raw[:sep].decode().split("\r\n")
    status = int(head_lines[0].split(" ", 2)[1])
    headers = {}
    for line in head_lines[1:]:
        k, _, v = line.partition(":")
        headers[k.strip().lower()] = v.strip()
    body = raw[sep + 4:]
    if "chunked" in headers.get("transfer-encoding", ""):
        body = _dechunk(body)
    return status, headers, body


def call_json(host, port, method, path, token, payload=None):
    """Returns (decoded JSON or None, headers). Raises NetError."""
    status, headers, body = http(host, port, method, path, token, payload)
    if status < 200 or status >= 300:
        try:
            msg = body[:60].decode()
        except UnicodeError:
            msg = ""
        raise NetError("HTTP %d %s" % (status, msg))
    if not body.strip():
        return None, headers
    try:
        return json.loads(body), headers
    except ValueError:
        raise NetError("bad JSON")


class Worker:
    POLL_MS = 2000
    VOLUME_GAP_MS = 250       # at most one absolute-volume command per this long (coalesced)
    STEP_GAP_MS = 120         # gap between volume up/down step commands
    MAX_STEPS = 20

    def __init__(self):
        self._lock = _thread.allocate_lock()
        self._running = False
        self._target = None
        self._cmds = []
        self._want_volume = None
        self._steps = 0
        now = time.ticks_ms()
        self._last_vol = time.ticks_add(now, -1000)
        self._last_step = time.ticks_add(now, -1000)
        self._next_poll = now
        self.snap = {"ok": False, "error": "Connecting..."}
        self.last_error = None
        self.art = None              # (key, kind, bytes) once cover art was fetched; kind/bytes None = no art
        self._art_key = None
        self.art_error = None         # short reason when the last art fetch failed

    # ---- backend hooks ----
    def target_id(self, target):
        raise NotImplementedError

    def poll(self, target):
        raise NotImplementedError

    def execute(self, target, name, arg):
        raise NotImplementedError

    def art_key(self, snap):
        """A hashable id of the current cover art (None = this backend has no art)."""
        return None

    def prefer_art(self, fmt):
        """Ask for a different image format next time ("jpg" or "png"); backends with art override."""
        pass

    def fetch_art(self, target, snap):
        """Return (kind, bytes) for the current cover art; raise NetError if there is none."""
        raise NetError("no cover art support")

    # ---- called from the UI (never blocks) ----
    def start(self):
        self._running = True
        try:
            _thread.stack_size(16 * 1024)
        except Exception:
            pass
        _thread.start_new_thread(self._run, ())

    def stop(self):
        self._running = False

    def set_target(self, target):
        with self._lock:
            self._target = target
            self._cmds = []
            self._want_volume = None
            self._steps = 0
            self._next_poll = time.ticks_ms()
            self._art_key = None
            self.art = None
            self.art_error = None
        self.snap = {"ok": False, "error": "Loading...", "tid": self.target_id(target)}

    def _queue(self, name, arg=None):
        with self._lock:
            self._cmds.append((name, arg))

    def play_pause(self):
        self._queue("play_pause")

    def next(self):
        self._queue("next")

    def previous(self):
        self._queue("previous")

    def seek(self, position):
        self._queue("seek", int(position))

    def set_volume(self, level):
        with self._lock:
            self._want_volume = int(level)

    def volume_step(self, clicks):
        with self._lock:
            n = self._steps + int(clicks)
            if n > self.MAX_STEPS:
                n = self.MAX_STEPS
            if n < -self.MAX_STEPS:
                n = -self.MAX_STEPS
            self._steps = n

    def snapshot(self):
        return self.snap

    # ---- worker thread ----
    def _run(self):
        while self._running:
            try:
                self._work()
            except Exception as e:        # the thread must never die
                self.last_error = str(e)
                print("media worker:", e)
            time.sleep_ms(40)

    def _run_cmd(self, target, name, arg):
        try:
            self.execute(target, name, arg)
        except NetError as e:
            self.last_error = str(e)
            print("media:", name, e)

    def _work(self):
        now = time.ticks_ms()
        with self._lock:
            target = self._target
            cmds = self._cmds
            self._cmds = []
            want = self._want_volume
            if want is not None and time.ticks_diff(now, self._last_vol) >= self.VOLUME_GAP_MS:
                self._want_volume = None
            else:
                want = None
            step = 0
            if self._steps and time.ticks_diff(now, self._last_step) >= self.STEP_GAP_MS:
                step = 1 if self._steps > 0 else -1
                self._steps -= step
        if target is None:
            return
        sent = False
        for name, arg in cmds:
            self._run_cmd(target, name, arg)
            sent = True
        if want is not None:
            self._last_vol = now
            self._run_cmd(target, "volume_set", want)
            sent = True
        if step:
            self._last_step = now
            self._run_cmd(target, "volume_step", step)
            sent = True
        if sent:
            self._next_poll = time.ticks_add(time.ticks_ms(), 400)
        if time.ticks_diff(time.ticks_ms(), self._next_poll) >= 0:
            self._poll(target)
            self._next_poll = time.ticks_add(time.ticks_ms(), self.POLL_MS)

    def _poll(self, target):
        try:
            snap = self.poll(target)
        except NetError as e:
            snap = {"ok": False, "error": str(e)[:60]}
        snap["tid"] = self.target_id(target)
        if self._target is target:        # ignore a result for a target we switched away from
            self.snap = snap
            if snap.get("ok"):
                self._fetch_art(target, snap)

    def _fetch_art(self, target, snap):
        """Fetch cover art once per distinct image (not on every poll)."""
        key = self.art_key(snap)
        if key == self._art_key:
            return
        self._art_key = key
        if key is None:
            self.art = (None, None, None)
            return
        try:
            kind, data = self.fetch_art(target, snap)
            self.art_error = None
        except NetError as e:
            print("art:", e)
            self.art_error = str(e)[:30]
            kind, data = None, None
        if self._target is target:
            self.art = (key, kind, data)
