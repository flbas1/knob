Project: Waveshare ESP32-S3-Knob-Touch-LCD-1.8, MicroPython + LVGL

Repos: flbas1/knob (public: firmware, board/, tools, tests, REBUILD.md) and flbas1/knob2 (to become the private config repo; it was public at last check and must be made private before any credentials go in).

Hardware facts (verified on the board)

ESP32-S3 with 16 MB flash, 8 MB octal PSRAM. Display is an ST77916 360x360 QSPI panel: CS=14, CLK=13, D0..D3=15,16,17,18, RST=21, backlight=47 (PWM, active high). Touch is a CST816S on I2C (SDA=11, SCL=12). The knob is two switches, not quadrature: GPIO8 is a clockwise click, GPIO7 is anticlockwise.
Built with lvgl_micropython (ESP-IDF 5.5.1, MicroPython 1.27). The build, flash, and copy steps are in REBUILD.md.

Working display setup, which took real effort. Do not simplify:

Manual panel reset on GPIO21, then reset_pin=None (the driver's own reset left the panel dead).
The knob's init table lives on the board's filesystem as /_st77916_init.py, from Waveshare's demo.
Two half-height PSRAM+DMA buffers (360x180x2), because a full-frame buffer fails with OSError 257.
An ST77916 subclass that must keep that exact class name. It adds QSPI framing to the per-flush commands and has a silent _flush_cb.
color_byte_order=BGR, rgb565_byte_swap=True, 80 MHz bus clock.
After any crash, unplug and replug the board (sometimes twice). Port errors (Errno 5) mean it re-enumerated.

Repo layout, deployed with ./board/deploy.sh

board/: main.py (hardware layer, the old c11), boot.py, hid.py, myBoot.py, wifi.py, creds.py, miniyaml.py, net.py, ma.py, ha.py, deploy.sh, _st77916_init.py, config.example.yml, secrets.example.json
board/apps/: sliders_demo.py, pc_volume.py, media.py
tools/: ma_probe.py, ha_probe.py (read-only, run on the Pi)
tests/test_board.py: 16 checks on a normal computer, with a fake server and a stubbed lvgl
REBUILD.md: the rebuild guide, with gotchas and troubleshooting
Never committed: board/secrets.json and board/config.yml.

Patterns

main.py builds an hw object: hw.root (360x360 container), hw.set_knob_handler(fn) (fn gets the signed click count since the last tick), hw.add_tick(fn) and hw.remove_tick(fn) (called every 10 ms), hw.set_backlight(pct), hw.net (ok, ssid, ip), hw.reset_root().
The knob is read with hard pin interrupts. A pulse must last at least MIN_PULSE_US (3 ms) to count.
An app is a module in /apps with start(hw, cfg) and optional stop(hw). It builds its UI inside hw.root. myBoot shows the areas, then the apps, adds a "Menu" or "Back" tab, and resolves $name values in cfg from secrets.json.
The build order matters: main.py builds the first screen, then starts TaskHandler.
Network I/O runs in a worker thread (net.Worker). The UI reads snapshot() and queues commands (play_pause, seek, set_volume, volume_step).
Backends (ma.py, ha.py) implement target_id, poll, and execute. Music Assistant targets use player_id. Home Assistant targets use entity_id.
Config is /config.yml (YAML), read by miniyaml.py. It rejects unsupported syntax and duplicate keys with line numbers. Secrets are in /secrets.json: wifi (a list of networks), ma_token, ha_token.
PC mode: a /as_hid flag file is checked by boot.py at boot. The "Reboot as HID" action sets it, and the Exit tab clears it. HID key-ups are sent on a later tick than key-downs. The escape hatch is mpremote fs rm :as_hid.
Never compare ticks_ms() against 0, because it wraps after about 6 days.

Status

Verified on hardware: display, touch, the knob, Wi-Fi scan and connect, PC (HID) mode with volume keys working on the Pi, and the Music Assistant probe output.
Tested only against fakes and not yet on the board: media.py, ma.py, ha.py, miniyaml.py, the config loader, and the Music Assistant and Home Assistant commands.
Unverified: Music Assistant command names (players/cmd/volume_set, player_queues/play_pause, seek, and others; they are constants in ma.py), the LVGL arc calls, and whether the TJPGD or LodePNG decoders are compiled into the build.

What I need from you

Output of tools/ha_probe.py (needs HA_URL and HA_TOKEN), with anything private blanked out.
Output of python3 tools/ma_probe.py --image <playing player id>, and this grep result: grep -rn "define LV_USE_TJPGD\|define LV_USE_LODEPNG" --include="lv_conf*.h" . | grep -v "/lib/lvgl/" from the lvgl_micropython folder.
Which players or groups belong to Living room and Bedroom, and which group is "whole house". For the TVs, which entities are Theater and Katelyn?
What the board does with media.py once deployed. Paste any "App error" text or traceback.
Confirmations for REBUILD.md: the flash size you built with (16 or 8), your pinned lvgl_micropython commit (d2d26467fa4cb9e99e569d899709043d086f7a6f, if the three checks matched), and whether knob2 is private yet.

Open items, in priority order

Prove media.py on the board, then cover art. The Music Assistant proxy_id image proxy size must be 160 or 256, with fmt=jpg. A baseline JPEG is needed for LVGL, and the decoder must exist in the build.
Fetch the config from the private repo knob2 over HTTPS with a read-only fine-grained token. Pin apps by commit and SHA-256.
The recovery logic: a boot counter that wipes /apps and the cached config.
The Mac HID failure. When it comes back to the top of the list, the checks are: flip the USB-C plug, the knob's "USB: host connected" status, system_profiler and hidutil output, macOS accessory permission, and booting the knob on battery or a charger before plugging it into the Mac.
Later ideas: the Tesla app over BLE (the S3XY Commander protocol hasn't been researched), freezing the code into the firmware (the A/B idea), and a public README note that it describes the earlier design.

How we work: give complete files, not fragments. Never paste secrets or tokens into chat. After any crash, replug the board. Keep working copies in board/.

---

Update (2026-12-18): `gemini/` plugin-factory app layer

- `gemini/` implements a dual-target (PC + MicroPython) plugin architecture (`KnobFactory`, `entities/`, `providers/`, `gui/` including `LightGui`, with `HA`, `WLED`, and `Tasmota` providers and a non-blocking coalescing sender thread).
- `gemini/myBoot.py` plugs into `board/main.py`'s `Hw` contract and `board/wifi.py`.
- `gemini/deploy.sh` deploys the proven `board/` hardware shell (`_st77916_init.py`, `wifi.py`, `main.py`, `boot.py`) together with `gemini/` via `mpremote`.
- PC tests (`gemini/test_factory.py`, `gemini/test_lightgui.py`) pass; hardware deployment via `./gemini/deploy.sh` is ready to run. See `gemini/NOTES.md` and `gemini/PROJECT_STATUS.md` for details.