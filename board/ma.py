"""Minimal Music Assistant client for the knob.

Talks to Music Assistant's HTTP API: POST <host>:<port>/api with
{"command": "...", "args": {...}} and a Bearer token. A worker thread does ALL network
I/O so the UI never blocks: it polls the target player and its queue every POLL_MS into
a snapshot dict, and sends queued commands. The UI only reads snapshot() and queues
commands; it never touches the network.

The command names are constants below so they are easy to fix. Check them against your
server's API docs at http://<ma-host>:8095/api-docs  (tools/ma_probe.py also tests them).
"""
import json
import socket
import time
import _thread

CMD_PLAYER_GET = "players/get"
CMD_ACTIVE_QUEUE = "player_queues/get_active_queue"
CMD_VOLUME_SET = "players/cmd/volume_set"
CMD_PLAY_PAUSE = "player_queues/play_pause"
CMD_NEXT = "player_queues/next"
CMD_PREVIOUS = "player_queues/previous"
CMD_SEEK = "player_queues/seek"

POLL_MS = 2000
VOLUME_GAP_MS = 250          # at most one volume command per this long (coalesced)
HTTP_TIMEOUT_S = 6
MAX_RESPONSE = 262144


class MAError(Exception):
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


def _parse(data):
    sep = data.find(b"\r\n\r\n")
    if sep < 0:
        raise MAError("bad HTTP response")
    head = data[:sep].decode()
    body = data[sep + 4:]
    status = int(head.split(" ", 2)[1])
    if "transfer-encoding: chunked" in head.lower():
        body = _dechunk(body)
    if status != 200:
        raise MAError("HTTP %d %s" % (status, body[:80].decode()))
    try:
        return json.loads(body)
    except ValueError:
        raise MAError("bad JSON")


def request(host, port, token, command, args=None, timeout=HTTP_TIMEOUT_S):
    """One API call. Returns the decoded JSON result; raises MAError."""
    body = json.dumps({"command": command, "args": args or {}}).encode()
    head = (
        "POST /api HTTP/1.1\r\nHost: %s:%d\r\nAuthorization: Bearer %s\r\n"
        "Content-Type: application/json\r\nContent-Length: %d\r\nConnection: close\r\n\r\n"
        % (host, port, token, len(body))
    ).encode()
    s = None
    try:
        addr = socket.getaddrinfo(host, port)[0][-1]
        s = socket.socket()
        s.settimeout(timeout)
        s.connect(addr)
        s.sendall(head + body)
        chunks = []
        total = 0
        while True:
            part = s.recv(1460)
            if not part:
                break
            chunks.append(part)
            total += len(part)
            if total > MAX_RESPONSE:
                raise MAError("response too large")
        data = b"".join(chunks)
    except OSError as e:
        raise MAError("network: %s" % e)
    finally:
        if s is not None:
            s.close()
    return _parse(data)


def summarize(player, queue, now):
    """Turn the raw player + queue JSON into the flat dict the UI uses."""
    queue = queue or {}
    snap = {"ok": True, "at": now}
    snap["player_name"] = player.get("display_name") or player.get("name")
    snap["state"] = player.get("playback_state") or player.get("state")
    snap["volume"] = player.get("volume_level")
    snap["muted"] = player.get("volume_muted")
    qi = queue.get("current_item") or {}
    mi = qi.get("media_item") or {}
    snap["queue_id"] = queue.get("queue_id") or player.get("player_id")
    snap["title"] = qi.get("name") or mi.get("name")
    artists = mi.get("artists") or []
    names = [a.get("name") for a in artists if isinstance(a, dict) and a.get("name")]
    snap["artist"] = ", ".join(names) or mi.get("artist") or ""
    album = mi.get("album")
    snap["album"] = album.get("name") if isinstance(album, dict) else (album or "")
    snap["duration"] = qi.get("duration") or mi.get("duration")
    snap["elapsed"] = queue.get("elapsed_time")
    snap["image"] = qi.get("image") or mi.get("image")      # used later for cover art
    return snap


class Client:
    def __init__(self, host, port, token):
        self.host = host
        self.port = port
        self.token = token
        self._lock = _thread.allocate_lock()
        self._running = False
        self._target = None
        self._cmds = []
        self._want_volume = None
        self._last_vol = 0
        self._next_poll = 0
        self.snap = {"ok": False, "error": "Connecting..."}
        self.last_error = None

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

    def set_target(self, player_id, volume_cmd=None):
        with self._lock:
            self._target = {"player_id": player_id, "volume_cmd": volume_cmd}
            self._cmds = []
            self._want_volume = None
            self._next_poll = 0
        self.snap = {"ok": False, "error": "Loading...", "pid": player_id}

    def command(self, name, args):
        with self._lock:
            self._cmds.append((name, args))

    def set_volume(self, level):
        with self._lock:
            self._want_volume = int(level)

    def snapshot(self):
        return self.snap

    # ---- worker thread ----
    def _run(self):
        while self._running:
            try:
                self._work()
            except Exception as e:        # the thread must never die
                self.last_error = str(e)
                print("ma worker:", e)
            time.sleep_ms(40)

    def _call(self, name, args):
        return request(self.host, self.port, self.token, name, args)

    def _safe_call(self, name, args):
        try:
            self._call(name, args)
        except MAError as e:
            self.last_error = str(e)
            print("ma:", name, e)

    def _work(self):
        now = time.ticks_ms()
        with self._lock:
            target = self._target
            cmds = self._cmds
            self._cmds = []
            want = self._want_volume
            if want is not None and time.ticks_diff(now, self._last_vol) >= VOLUME_GAP_MS:
                self._want_volume = None
            else:
                want = None
        if target is None:
            return
        sent = False
        for name, args in cmds:
            self._safe_call(name, args)
            sent = True
        if want is not None:
            self._last_vol = now
            self._safe_call(target.get("volume_cmd") or CMD_VOLUME_SET,
                            {"player_id": target["player_id"], "volume_level": want})
            sent = True
        if sent:
            self._next_poll = time.ticks_add(time.ticks_ms(), 400)
        if time.ticks_diff(time.ticks_ms(), self._next_poll) >= 0:
            self._poll(target)
            self._next_poll = time.ticks_add(time.ticks_ms(), POLL_MS)

    def _poll(self, target):
        pid = target["player_id"]
        try:
            player = self._call(CMD_PLAYER_GET, {"player_id": pid})
            try:
                queue = self._call(CMD_ACTIVE_QUEUE, {"player_id": pid})
            except MAError:
                queue = None            # a player with no queue yet is fine
            if not isinstance(player, dict):
                raise MAError("player not found")
            snap = summarize(player, queue, time.ticks_ms())
        except MAError as e:
            snap = {"ok": False, "error": str(e)[:60]}
        snap["pid"] = pid
        if self._target is target:      # ignore a result for a target we switched away from
            self.snap = snap
