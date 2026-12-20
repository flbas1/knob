"""Board launcher (myBoot) bridging board/main.py Hw contract to KnobFactory + gui/ plugins."""

import gc
import os
import sys
import time
import machine
import lvgl as lv

try:
    import wifi
except ImportError:
    wifi = None

if "/apps" not in sys.path:
    sys.path.append("/apps")

from config_loader import load_data_file
from factory import KnobFactory
from gui.discovery import discover_handlers as discover_guis

HID_FLAG = "/as_hid"

WHITE = lv.color_hex(0xFFFFFF)
ACCENT = lv.color_hex(0x00A0FF)
ROW = lv.color_hex(0x1E2A36)
GREY = lv.color_hex(0x8090A0)

_state = {
    "factory": None,
    "guis": {},
    "error": None,
    "timer": None,
    "app_mod": None,
    "app_name": None,
}


def _trunc(text, n):
    return text if len(text) <= n else text[: n - 3] + "..."


def _label(parent, text, dy, color=WHITE):
    lbl = lv.label(parent)
    lbl.set_text(text)
    lbl.set_style_text_color(color, 0)
    lbl.align(lv.ALIGN.CENTER, 0, dy)
    return lbl


def _make_cb(fn, arg):
    def cb(_e):
        fn(arg)
    return cb


def _add_tab(root, text, fn):
    tab = lv.obj(root)
    tab.set_size(90, 28)
    tab.set_style_radius(14, 0)
    tab.set_style_bg_color(ROW, 0)
    tab.set_style_border_width(0, 0)
    tab.align(lv.ALIGN.CENTER, 0, 142)
    lbl = lv.label(tab)
    lbl.set_text(text)
    lbl.set_style_text_color(WHITE, 0)
    lbl.center()
    tab.add_event_cb(_make_cb(fn, None), lv.EVENT.CLICKED, None)


def _show_list(hw, title, items, on_pick, back=None, footer=None):
    root = hw.reset_root()
    _label(root, title, -125, ACCENT)
    n = len(items)
    gap = 62
    top = -((n - 1) * gap) // 2 + 10
    for i in range(n):
        row = lv.obj(root)
        row.set_size(240, 52)
        row.set_style_radius(14, 0)
        row.set_style_bg_color(ROW, 0)
        row.set_style_border_width(0, 0)
        row.align(lv.ALIGN.CENTER, 0, top + i * gap)
        lbl = lv.label(row)
        lbl.set_text(items[i])
        lbl.set_style_text_color(WHITE, 0)
        lbl.center()
        row.add_event_cb(_make_cb(on_pick, i), lv.EVENT.CLICKED, None)
    if n == 0:
        _label(root, "Nothing configured", 0)
    if footer:
        _label(root, footer, 145, GREY)
    if back is not None:
        _add_tab(root, "Back", back)


def _load_wifi_networks():
    if wifi is None:
        return [], "No wifi module"
    nets, err = wifi.load_networks("/secrets.json")
    if nets:
        return nets, None
    try:
        data = load_data_file("/secrets.yml")
        raw_nets = data.get("wifi")
        if isinstance(raw_nets, list):
            out = []
            for entry in raw_nets:
                if isinstance(entry, dict) and entry.get("ssid"):
                    out.append({"ssid": entry["ssid"], "password": entry.get("password", "")})
            if out:
                return out, None
        ssid = data.get("ssid")
        if ssid:
            return [{"ssid": ssid, "password": data.get("password", "")}], None
    except Exception:
        pass
    return [], err or "No Wi-Fi credentials"


def _file_exists(path):
    try:
        open(path, "r").close()
        return True
    except OSError:
        return False


def _resolve_config_path(hw):
    """Prefer /<ssid>.yml when connected to Wi-Fi, falling back to /config.yml."""
    ssid = hw.net.get("ssid") if hw.net.get("ok") else None
    if ssid:
        ssid_path = "/%s.yml" % ssid
        if _file_exists(ssid_path):
            return ssid_path
    return "/config.yml"


def _init_factory(hw):
    _state["error"] = None
    config_path = _resolve_config_path(hw)
    secrets_path = "/secrets.yml" if _file_exists("/secrets.yml") else "/secrets.json"

    try:
        _state["factory"] = KnobFactory(
            config_path=config_path,
            secrets_path=secrets_path,
            entities_dir="/entities",
            providers_dir="/providers",
        )
        _state["guis"] = discover_guis("/gui")
    except Exception as e:
        sys.print_exception(e)
        _state["factory"] = None
        _state["error"] = "%s: %s" % (config_path, e)


def _stop_app(hw):
    mod = _state.get("app_mod")
    if mod is not None:
        try:
            if hasattr(mod, "stop"):
                mod.stop(hw)
        except Exception as e:
            sys.print_exception(e)
        sys.modules.pop(_state.get("app_name"), None)
        _state["app_mod"] = None
        _state["app_name"] = None
    gc.collect()


def _reset_soon(hw, message):
    """Show a message, then reset after 1.5 s (gives LVGL time to draw it)."""
    root = hw.reset_root()
    _label(root, message, 0)
    _state["timer"] = lv.timer_create(lambda _t: machine.reset(), 1500, None)


def _reboot_as_hid(hw):
    try:
        with open(HID_FLAG, "w") as f:
            f.write("1")
    except Exception as e:
        sys.print_exception(e)
        root = hw.reset_root()
        _label(root, "Could not set flag", 0)
        return
    _reset_soon(hw, "Rebooting as USB HID...")


def _exit_hid(hw):
    _stop_app(hw)
    try:
        os.remove(HID_FLAG)
    except OSError:
        pass
    _reset_soon(hw, "Leaving PC mode...")


def run(hw):
    def launch_app(name, cfg=None, tab_text="Back", tab_cb=None):
        _stop_app(hw)
        hw.set_knob_handler(None)
        root = hw.reset_root()
        try:
            mod = __import__(name)
            _state["app_mod"] = mod
            _state["app_name"] = name
            mod.start(hw, cfg or {})
        except Exception as e:
            sys.print_exception(e)
            _stop_app(hw)
            root = hw.reset_root()
            _label(root, "App error", -30, ACCENT)
            _label(root, _trunc(str(e), 32), 10)
        if tab_cb is not None:
            _add_tab(root, tab_text, tab_cb)

    def show_areas(_=None):
        _stop_app(hw)
        hw.set_knob_handler(None)
        gc.collect()
        if _state["factory"] is None and _state["error"] is None:
            _init_factory(hw)
        factory = _state["factory"]
        if factory is None:
            root = hw.reset_root()
            _label(root, "Config error", -20, ACCENT)
            _label(root, _trunc(_state["error"] or "Unknown", 32), 15)
            return

        areas = factory.list_areas()
        apps = factory.list_apps()
        labels = list(areas) + [a.get("label", a.get("app", "App")) for a in apps]

        def on_pick(idx):
            if idx < len(areas):
                show_entities(areas[idx])
                return
            entry = apps[idx - len(areas)]
            if entry.get("action") == "reboot_hid":
                _reboot_as_hid(hw)
            elif entry.get("app"):
                launch_app(entry["app"], entry.get("cfg"), "Menu", show_areas)

        net = hw.net
        if net.get("ok"):
            footer = "Wi-Fi: " + str(net.get("ssid"))
        elif wifi is not None and wifi.connected():
            footer = "Wi-Fi: connected"
        else:
            footer = "Offline"
        _show_list(hw, "Where are you?", labels, on_pick, footer=footer)

    def show_entities(area):
        hw.set_knob_handler(None)
        factory = _state["factory"]
        entries = factory.list_entities(area=area)
        labels = [e.get("label") or e.get("entity_id", "?") for e in entries]
        _show_list(
            hw,
            area,
            labels,
            lambda i: launch_entity(area, entries[i]),
            back=show_areas,
        )

    def launch_entity(area, entry):
        hw.set_knob_handler(None)
        root = hw.reset_root()
        factory = _state["factory"]
        entity_id = entry.get("entity_id")
        entity_type = entry.get("type")

        try:
            entity = factory.create_entity(entity_id, area=area)
            if entity.provider is not None:
                entity.provider.start_worker()
            if hw.net.get("ok") and hasattr(entity, "refresh_from_provider"):
                try:
                    entity.refresh_from_provider()
                except Exception as e:
                    print("sync:", e)

            gui_cls = _state["guis"].get(entity_type)
            if gui_cls is None:
                raise KeyError("No GUI plugin for '%s'" % entity_type)

            gui = gui_cls(entity, screen=root)
            gui.build()
            hw.set_knob_handler(gui.on_rotary)
        except Exception as e:
            sys.print_exception(e)
            hw.set_knob_handler(None)
            root = hw.reset_root()
            _label(root, "Entity error", -30, ACCENT)
            _label(root, _trunc(str(e), 32), 10)

        _add_tab(root, "Back", lambda _=None: show_entities(area))

    def start_wifi():
        root = hw.reset_root()
        _label(root, "Wi-Fi", -125, ACCENT)
        status = _label(root, "", 0)
        networks, err = _load_wifi_networks()
        conn = None
        if networks:
            conn = wifi.Connector(networks, lambda text: status.set_text(text[:40]))
            conn.start()
        else:
            print("wifi:", err)
            status.set_text((err or "No Wi-Fi")[:40])

        info = {"done_at": None}

        def tick():
            now = time.ticks_ms()
            if conn is not None and not conn.done:
                conn.step()
                return
            if info["done_at"] is None:
                info["done_at"] = now
                if conn is not None and conn.ok:
                    hw.net["ok"] = True
                    hw.net["ssid"] = conn.ssid
                    hw.net["ip"] = conn.ip
                return
            if time.ticks_diff(now, info["done_at"]) >= 1200:
                hw.remove_tick(tick)
                show_areas()

        def skip(_=None):
            hw.remove_tick(tick)
            show_areas()

        _add_tab(root, "Skip", skip)
        hw.add_tick(tick)

    try:
        import hid
        in_hid = hid.active
    except ImportError:
        in_hid = False

    if in_hid:
        launch_app("pc_volume", {}, "Exit", lambda _=None: _exit_hid(hw))
    elif wifi is None:
        show_areas()
    else:
        start_wifi()
