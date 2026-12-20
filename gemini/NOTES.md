# Knob – Architecture & Handoff Notes

## Overview
`knob` is a dual-target (PC / CPython & MicroPython) smart-home controller using a zero-intervention **Plugin Factory** pattern:
- Drop a new entity module into `entities/` or provider module into `providers/` or GUI module into `gui/`, and it auto-registers via `ENTITY_TYPE` / `PROVIDER_TYPE` / `GUI_TYPE` class attributes—no manual registry edits required.
- All core modules avoid `pyyaml`, `pathlib`, `os.path`, `importlib.util`, `abc`, `typing`, and `copy` so the exact same code runs on both CPython and MicroPython.

## Key Files
- `<ssid>.yml` (or fallback `config.yml`) – Per-Wi-Fi-network room (`areas`) → entity definitions (`entity_id`, `type`, `provider`, `capabilities`).
- `secrets.yml` / `secrets.json` – Wi-Fi credentials (`wifi` list or `ssid`/`password`) and provider endpoints/tokens (`HA`, `WLED`, `Tasmota`). **Never commit secrets to git.**
- `config_loader.py` – Zero-dependency YAML/JSON loader (`load_data_file`, `normalize_config`, `extract_provider_secrets`).
- `discovery.py` – Shared MicroPython-safe plugin scanner (`os.listdir` + `__import__`).
- `factory.py` – `KnobFactory`: loads `<ssid>.yml` / `config.yml` + secrets, auto-discovers plugins, caches provider instances, and binds entities to providers (`create_entity`, `create_area_entities`, `list_areas`, `list_entities`, `reload`).
- `myBoot.py` – Board launcher plugging into `../board/main.py`'s `Hw` contract: connects Wi-Fi (via `../board/wifi.py`, reading `/secrets.json` or `/secrets.yml`), loads `/<ssid>.yml` (falling back to `/config.yml`), shows area → entity lists, syncs initial entity state, launches matching `gui/` plugin inside `hw.root`, hooks `hw.set_knob_handler(gui.on_rotary)`, and adds a `"Back"` tab.
- `deploy.sh` – Deploys the proven hardware shell from `../board/` (`_st77916_init.py`, `wifi.py`, `main.py`, `boot.py`) together with `gemini/` core, plugins, `<ssid>.yml` / `config.yml`, and secrets via `mpremote`.
- `logging.py` – Rotating file logger on PC, `_SimpleLogger` stdout fallback on MicroPython. *(Note: `logging.py` at the root shadows stdlib `logging` if scripts are run from inside `gemini/`; consider renaming to `knob_logging.py` later.)*
- `entities/`
  - `base.py` – `EntityHandler` (`ENTITY_TYPE`, `send_command(params)`).
  - `light.py` – `LightHandler` (`ENTITY_TYPE = "light"`, includes `refresh_from_provider()`).
  - `switch.py` – `SwitchHandler` (`ENTITY_TYPE = "switch"`).
  - `discovery.py` – MicroPython-safe auto-discovery for `EntityHandler` subclasses.
- `providers/`
  - `base.py` – `Provider` (`PROVIDER_TYPE`, optional non-blocking `_thread` coalescing worker via `start_worker()`/`stop_worker()`, `urequests` + raw `socket` HTTP/1.1 fallback with 5s timeout on MicroPython, `urllib.request` on PC, `Authorization: Bearer <token>`).
  - `ha.py` (`PROVIDER_TYPE = "HA"`) – Home Assistant `POST /api/services/<domain>/turn_on|turn_off` and `GET /api/states/<entity_id>`.
  - `wled.py` (`PROVIDER_TYPE = "WLED"`) – WLED `POST`/`GET /json/state`.
  - `tasmota.py` (`PROVIDER_TYPE = "Tasmota"`) – Tasmota `GET /cm?cmnd=...`.
  - `discovery.py` – MicroPython-safe auto-discovery for `Provider` subclasses.
- `gui/`
  - `base.py` – `EntityGui` (`GUI_TYPE`, `SCREEN_WIDTH = 360`, `SCREEN_HEIGHT = 360`).
  - `lightgui.py` – `LightGui` (`GUI_TYPE = "light"`): 360×360 center-origin LVGL 9/8-compatible layout (`lv.button` fallback) with top brightness arc (`195°–345°`), bottom RGB hue arc (`15°–165°`), tap-to-focus glow, `on_rotary(delta)` fine-tuning, and center `mdi:light` / `mdi:lights` toggle button.
  - `discovery.py` – MicroPython-safe auto-discovery for `EntityGui` subclasses.

## PC Tests (Do Not Need to Copy to MicroPython)
- `python3 test_factory.py` – Tests `config.yml` & `secrets.yml` loading, plugin auto-discovery, and real `HA`, `WLED`, and `Tasmota` HTTP payloads (mocked `urllib.request.urlopen`).
- `python3 test_lightgui.py` – Tests `gui/` discovery, `mdi:light` vs `mdi:lights`, tap-to-toggle, focus glow switching, and rotary encoder fine-tuning (mocked `lvgl`).

## Next Steps (When Resuming)
1. **Deploy & Verify on Hardware**:
   - Run `./deploy.sh` from `gemini/` (with board connected on `/dev/ttyACM0`, or `PORT=... ./deploy.sh`).
   - Unplug/replug the knob and verify Wi-Fi connect, area/entity menus, `LightGui` rendering, touch arcs, rotary control, and live HA/WLED/Tasmota updates.
2. **Polish & Cleanup**:
   - Respect `entity.capabilities` in `LightGui` (e.g., hide/disable brightness or color arcs when `false`).
   - Load compiled LVGL MDI font (`U+F0335`, `U+F1253`) and pass as `mdi_font` to `LightGui` (currently falls back to `"mdi:light"` / `"mdi:lights"` text).
   - Add `secrets.yml` to `../.gitignore` before committing `gemini/` to git, and remove stale root-level duplicates (`light.py`, `switch.py`, `ha.py`, `wled.py`, `tasmota.py`, deprecated `main.py`).
   - Rename `logging.py` to `knob_logging.py`.
3. **Future (`update.py`)**:
   - Pull updated `config.yml`, `providers/*.py`, and `entities/*.py` from git, then call `factory.reload()`.
