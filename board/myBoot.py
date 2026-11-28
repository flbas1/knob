"""myBoot - navigation + app launcher (step 2: adds PC / HID mode).

Config is still hard-coded; later it comes from the host / git.

App contract (a module in /apps):
    start(hw, cfg)   build the UI inside hw.root, register hw.set_knob_handler(fn)
    stop(hw)         optional: stop timers / release anything the app created

Config entries with "action" instead of "app" run a built-in action:
    "reboot_hid"     set the /as_hid flag and reset; boot.py then starts USB HID
"""
import os
import sys
import gc
import machine
import lvgl as lv

if "/apps" not in sys.path:
    sys.path.append("/apps")

WHITE = lv.color_hex(0xFFFFFF)
ACCENT = lv.color_hex(0x00A0FF)
ROW = lv.color_hex(0x1E2A36)

HID_FLAG = "/as_hid"

# Step 2: hard-coded. Later: downloaded from the host for the current network.
CONFIG = {
    "areas": [
        {"name": "Living room", "apps": [
            {"label": "Sliders demo", "app": "sliders_demo", "cfg": {"title": "Living room"}},
        ]},
        {"name": "Bedroom", "apps": [
            {"label": "Sliders demo", "app": "sliders_demo", "cfg": {"title": "Bedroom"}},
        ]},
        {"name": "PC (USB)", "apps": [
            {"label": "Reboot as HID", "action": "reboot_hid"},
        ]},
        {"name": "Tesla", "apps": []},
    ]
}

state = {"mod": None, "name": None, "timer": None}


def _label(parent, text, dy, color=WHITE):
    lbl = lv.label(parent)
    lbl.set_text(text)
    lbl.set_style_text_color(color, 0)
    lbl.align(lv.ALIGN.CENTER, 0, dy)
    return lbl


def _make_cb(fn, arg):
    def cb(e):
        fn(arg)
    return cb


def _add_tab(root, text, fn):
    """Small tap target at the bottom of the screen (we have no push switch)."""
    tab = lv.obj(root)
    tab.set_size(90, 28)
    tab.set_style_radius(14, 0)
    tab.set_style_bg_color(ROW, 0)
    tab.set_style_border_width(0, 0)
    tab.align(lv.ALIGN.CENTER, 0, 150)
    lbl = lv.label(tab)
    lbl.set_text(text)
    lbl.set_style_text_color(WHITE, 0)
    lbl.center()
    tab.add_event_cb(_make_cb(fn, None), lv.EVENT.CLICKED, None)


def _stop_app(hw):
    mod = state["mod"]
    if mod is not None:
        try:
            if hasattr(mod, "stop"):
                mod.stop(hw)
        except Exception as e:
            sys.print_exception(e)
        sys.modules.pop(state["name"], None)
        state["mod"] = None
        state["name"] = None
    gc.collect()


def _show_list(hw, title, items, on_pick, back=None):
    root = hw.reset_root()
    _label(root, title, -125, ACCENT)
    n = len(items)
    gap = 62
    top = -((n - 1) * gap) // 2 + 10
    for i in range(n):
        row = lv.obj(root)
        row.set_size(230, 52)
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
        _label(root, "Nothing configured yet", 0)
    if back is not None:
        _add_tab(root, "Back", back)


def _reset_soon(hw, message):
    """Show a message, then reset after 1.5 s (gives LVGL time to draw it)."""
    root = hw.reset_root()
    _label(root, message, 0)
    state["timer"] = lv.timer_create(lambda t: machine.reset(), 1500, None)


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
    try:
        os.remove(HID_FLAG)
    except OSError:
        pass
    _reset_soon(hw, "Leaving PC mode...")


def run(hw):
    def show_areas(_=None):
        _stop_app(hw)
        areas = CONFIG["areas"]
        _show_list(hw, "Where are you?", [a["name"] for a in areas],
                   lambda i: show_apps(areas[i]))

    def pick(apps, i):
        entry = apps[i]
        action = entry.get("action")
        if action == "reboot_hid":
            _reboot_as_hid(hw)
        else:
            launch(entry)

    def show_apps(area):
        apps = area["apps"]
        _show_list(hw, area["name"], [a["label"] for a in apps],
                   lambda i: pick(apps, i), back=show_areas)

    def launch(entry, tab_text="Menu", tab_cb=None):
        if tab_cb is None:
            tab_cb = show_areas
        _stop_app(hw)
        root = hw.reset_root()
        name = entry["app"]
        try:
            mod = __import__(name)
            state["mod"] = mod
            state["name"] = name
            mod.start(hw, entry.get("cfg", {}))
        except Exception as e:
            sys.print_exception(e)
            _stop_app(hw)
            root = hw.reset_root()
            _label(root, "App error", -40, ACCENT)
            _label(root, str(e)[:28], 0)
        _add_tab(root, tab_text, tab_cb)   # created last, so it sits on top

    # Booted as a USB HID device (boot.py saw /as_hid)? Go straight to PC control.
    try:
        import hid
        in_hid = hid.active
    except ImportError:
        in_hid = False

    if in_hid:
        launch({"app": "pc_volume", "cfg": {}}, "Exit", lambda _=None: _exit_hid(hw))
    else:
        show_areas()
