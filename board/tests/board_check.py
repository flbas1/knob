"""Run ON the knob to check that each server in /config.yml is reachable and the token works:

    mpremote connect /dev/ttyACM0 run tools/board_check.py

It uses the board's own Wi-Fi and the same code the media app uses, so a result here
(good or bad) is what the app sees. Tokens are never printed, only their length.
Needs the board files deployed (./board/deploy.sh) and the knob connected to Wi-Fi.
"""
import net
import creds
import miniyaml
import wifi

print("Wi-Fi connected:", wifi.connected())
if not wifi.connected():
    print("The knob is not on Wi-Fi. Replug it and wait for the 'Where are you?' screen first.")
    raise SystemExit

try:
    cfg = miniyaml.load("/config.yml")
except OSError:
    raise SystemExit("There is no /config.yml on the board (copy board/config.yml and run ./board/deploy.sh).")
except Exception as e:
    raise SystemExit("config.yml is not valid: %s" % e)

HINTS = {
    "401": "the token was rejected: make a new one (HA: profile page > long-lived access tokens; "
           "MA: its settings) and put it in secrets.json under the name the config uses",
    "403": "the token is valid but not allowed",
    "404": "not found: wrong entity_id/player_id, or the path is not served by this server",
}


def explain(msg):
    for code, hint in HINTS.items():
        if "HTTP " + code in msg:
            return "   -> " + hint
    if "network" in msg:
        return "   -> cannot connect: wrong host or port, the server is off, or it is on another network/VLAN"
    return ""


checked = 0
for area in cfg.get("areas", []):
    for app in area.get("apps", []):
        if app.get("app") != "media":
            continue
        checked += 1
        c = creds.resolve(app.get("cfg", {}))
        backend = c.get("backend", "music_assistant")
        srv = c.get("server") or c.get("ma") or {}
        host, token = srv.get("host"), srv.get("token")
        port = srv.get("port", 8123 if backend == "home_assistant" else 8095)
        print("\n== %s / %s   [%s %s:%s]" % (area.get("name"), app.get("label"), backend, host, port))
        if not host:
            print("  server host is missing in the config")
            continue
        if not token:
            print("  token is EMPTY: secrets.json has no value for the name the config uses (e.g. $ha_token)")
            continue
        print("  token present (%d characters)" % len(token))

        try:
            if backend == "home_assistant":
                status, headers, body = net.http(host, port, "GET", "/api/", token)
            else:
                status, headers, body = net.http(host, port, "POST", "/api", token,
                                                 {"command": "players/get",
                                                  "args": {"player_id": "x"}})
            print("  server answered HTTP", status, "(for MA, 404/500 here only means 'no such player')"
                  if backend != "home_assistant" else body[:60])
            if status == 401:
                print("  -> the token was rejected")
                continue
        except net.NetError as e:
            print("  CANNOT REACH:", e)
            print(explain(str(e)))
            continue

        for t in c.get("targets", []):
            name = t.get("name")
            try:
                if backend == "home_assistant":
                    import ha
                    obj, hdrs = net.call_json(host, port, "GET", "/api/states/" + t["entity_id"], token)
                    s = ha.summarize(obj, 0)
                    print("  OK  %-12s %s  state=%s volume=%s mode=%s seek=%s" % (
                        name, t["entity_id"], s["state"], s["volume"], s["volume_mode"], s["can_seek"]))
                else:
                    import ma
                    p = ma.request(host, port, token, "players/get", {"player_id": t["player_id"]})
                    if not isinstance(p, dict):
                        print("  --  %-12s %s  not found" % (name, t["player_id"]))
                    else:
                        print("  OK  %-12s %s  state=%s volume=%s" % (
                            name, t["player_id"], p.get("playback_state"), p.get("volume_level")))
            except net.NetError as e:
                print("  FAIL %-11s %s" % (name, e))
                print(explain(str(e)))
            except KeyError as e:
                print("  FAIL %-11s the target has no %s" % (name, e))

if not checked:
    print("No media apps found in /config.yml")
