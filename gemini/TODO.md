# Knob (`gemini/`) – TODO

## Hardware Verification (Next Up)
- [ ] Run `./deploy.sh` from `gemini/` and replug the knob.
- [ ] Verify `LightGui` fixes on hardware:
  - [ ] No 1 px green border around the 360×360 viewport.
  - [ ] Top arc controls brightness; bottom arc controls RGB hue (no touch stealing).
  - [ ] RGB rainbow track + slider thumb indicator visible on bottom arc.
  - [ ] Vector lightbulb icon renders (single bulb for `light.*`, double bulb for `group.*`).
  - [ ] Rotary knob fine-tunes whichever arc has focus glow.
- [ ] Verify live Home Assistant control (`light.officelight`: toggle, brightness, color, initial state sync).
- [ ] Verify WLED provider on live hardware (`POST`/`GET /json/state`: toggle, brightness, RGB color, initial state sync).
- [ ] Verify Tasmota provider on live hardware (`GET /cm?cmnd=...`: `Power`, `Dimmer`, `HSBColor`, plus `fetch_state` via `Status 11` if needed).
- [ ] Verify USB HID mode end-to-end (`Reboot as HID` → `pc_volume` → `Exit` back to normal mode).
- [ ] Test per-network config (`<ssid>.yml`) on a second Wi-Fi network.

## UI & Features
- [ ] Enforce `entity.capabilities` (`power`, `brightness`, `color`) in `gui/lightgui.py` (hide/disable unsupported controls, e.g., `light.desk_lamp`).
- [ ] Add `SwitchGui` (`gui/switchgui.py`) for `type: switch` entities.
- [ ] Compile and deploy an LVGL MDI font (`U+F0335`, `U+F1253`) and pass as `mdi_font` to `LightGui`.
- [ ] Add `WLED` and `Tasmota` entries (`type`, `endpoint`, `token`) to `secrets.yml` and add live-provider / `fetch_state` unit tests in `test_factory.py`.
- [ ] Add `update.py` to pull updated `config.yml` / `<ssid>.yml` and plugins from git, then call `factory.reload()`.

## Repo Hygiene
- [ ] Add `secrets.yml` to `../.gitignore` before committing `gemini/` to git.
- [ ] Delete `../config/` and `../config2/` when ready.
- [ ] Rename `gemini/logging.py` to `gemini/knob_logging.py` so it doesn't shadow stdlib `logging`.
- [ ] Remove legacy root-level duplicates in `gemini/` (`light.py`, `switch.py`, `ha.py`, `wled.py`, `tasmota.py`, `main.py`, `entity_provider_binding.py`, `test_binding.py`, `test.py`, `demo.py`).
