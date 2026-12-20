# Knob – Project Status

Modular entity / provider / GUI plugin framework for the Waveshare ESP32-S3-Knob-Touch-LCD-1.8 (MicroPython + LVGL 9) and PC testing (CPython).

## Current Structure (`gemini/`)

```
gemini/
├── <ssid>.yml              # Per-network area -> entity definitions (falls back to config.yml)
├── config.yml              # Fallback area -> entity definitions
├── secrets.yml             # Wi-Fi & provider credentials (never commit)
├── config_loader.py        # Zero-dependency YAML/JSON loader
├── discovery.py            # MicroPython-safe os.listdir + __import__ scanner
├── factory.py              # KnobFactory: config/secrets + plugin wiring
├── myBoot.py               # Board launcher for ../board/main.py Hw contract
├── deploy.sh               # Deploy ../board/ hardware shell + gemini/ to ESP32-S3
├── entities/
│   ├── base.py             # EntityHandler base protocol
│   ├── light.py            # LightHandler (on, brightness, hue/sat, kelvin, scenes, sync)
│   ├── switch.py           # SwitchHandler (on/off, label)
│   └── discovery.py        # Auto-discovers EntityHandler plugins
├── providers/
│   ├── base.py             # Provider base (coalescing _thread worker, socket/urequests/urllib)
│   ├── ha.py               # Home Assistant REST API (/api/services & /api/states)
│   ├── wled.py             # WLED JSON API (/json/state)
│   ├── tasmota.py          # Tasmota HTTP API (/cm?cmnd=...)
│   └── discovery.py        # Auto-discovers Provider plugins
├── gui/
│   ├── base.py             # EntityGui base (360x360)
│   ├── lightgui.py         # LightGui (brightness/hue arcs, focus glow, rotary, center toggle)
│   └── discovery.py        # Auto-discovers EntityGui plugins
├── test_factory.py         # PC tests for discovery, config, and HA/WLED/Tasmota payloads
└── test_lightgui.py        # PC tests for LightGui layout, touch, and rotary
```

## Status

### Complete & Verified on PC
- **Plugin discovery & factory** (`factory.py`, `discovery.py`, `config_loader.py`) — MicroPython-safe (no `os.path`, `pyyaml`, `pathlib`, `abc`, `typing`).
- **Entity & Provider protocols** — `HAProvider`, `WLEDProvider`, and `TasmotaProvider` translate entity updates to real HTTP calls and support state fetching (`fetch_state` / `refresh_from_provider`).
- **Non-blocking background sender** — `Provider.start_worker()` coalesces rapid arc/rotary updates in a `_thread` loop so LVGL stays responsive.
- **Board launcher & deploy** — `myBoot.py` integrates with `../board/main.py` (`Hw` object, `hw.root`, `hw.set_knob_handler`, `../board/wifi.py`) and `deploy.sh` packages everything for `mpremote`.
- **Unit tests** — `python3 test_factory.py` and `python3 test_lightgui.py` both pass with mocked HTTP and mocked LVGL.

### Pending Hardware Verification & Next Steps
- **Flash & test on ESP32-S3** — Run `./deploy.sh` from `gemini/` with the knob connected, then verify Wi-Fi, menus, `LightGui` touch/rotary, and live Home Assistant / WLED / Tasmota control.
- **Capabilities enforcement** — Respect `entity.capabilities` (`power`, `brightness`, `color`) in `LightGui`.
- **MDI icon font** — Deploy a compiled LVGL font with `U+F0335` and `U+F1253` and pass it as `mdi_font` to `LightGui`.
- **Repo hygiene** — Add `secrets.yml` to `../.gitignore` before committing `gemini/`, rename `logging.py` to `knob_logging.py`, and remove legacy root-level duplicates (`light.py`, `switch.py`, `ha.py`, `wled.py`, `tasmota.py`, `main.py`, `entity_provider_binding.py`).
