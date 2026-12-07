# Knob rebuild guide

Waveshare ESP32-S3-Knob-Touch-LCD-1.8 running MicroPython + LVGL, built with
[lvgl_micropython](https://github.com/lvgl-micropython/lvgl_micropython) on a Raspberry Pi 5.

Items marked **CONFIRM** are values I could not verify from the working setup. Check them
against your machine once, then replace the marker with the real value.

---

## 0. The board

| Part | Detail |
|---|---|
| MCU | ESP32-S3 (QFN56, rev v0.2), 16 MB flash (`flash_id` reports 16MB), 8 MB octal PSRAM |
| Display | ST77916, 360x360, **QSPI**: CS=14, CLK=13, D0..D3=15,16,17,18, RST=21, backlight=47 (active high, PWM works) |
| Touch | CST816S on I2C: SDA=11, SCL=12, address 0x15 |
| Knob | Two-way pulse switch, **not** quadrature: GPIO8 = clockwise click, GPIO7 = anticlockwise click, no push switch |

---

## 1. One-time host setup

Tools that worked: git, Python 3.13.5, cmake 3.31.6, ninja 1.12.1.

```bash
sudo apt install git python3 cmake ninja-build pipx wget
pipx ensurepath
pipx install mpremote

# serial access without sudo (log out and back in afterwards)
sudo usermod -aG dialout $USER
```

---

## 2. Get the source

```bash
mkdir -p ~/knob-dev && cd ~/knob-dev
git clone --recurse-submodules https://github.com/lvgl-micropython/lvgl_micropython
cd lvgl_micropython
git submodule update --init --recursive
```

Upstream moves, so pin what works:

```bash
git rev-parse HEAD        # record the output below
# Known-good commit: CONFIRM  ________________________________
# git checkout <that commit> && git submodule update --init --recursive
```

Submodule versions in the working build (`git submodule status`):

```
 6ad390fc5093bcbf785b7ad103484501d11d8c2a lib/SDL (release-2.26.0-4202-g6ad390fc5)
 fcae32885b0296b32044cb99ecbdc50d98dddb83 lib/esp-idf (v5.5.1)
 c016f72d4c125098287be5e83c0f1abed4706ee5 lib/lvgl (v9.3.0-556-gc016f72d4)
 78ff170de9e32c79db6e64d3e33d2bd60002bdcd lib/micropython (v1.27.0)
 3cf6bf5eb16f5eadd4a058e41596145c407a79ad lib/pycparser (release_v2.21)
```

The build uses its **own** ESP-IDF (`lib/esp-idf`, v5.5.1), not a system install.

---

## 3. Build

Rules learned the hard way:

- **Never run `make.py` with sudo.** It leaves root-owned files in the build directory and the next build fails with `Permission denied`. If that happens: `sudo chown -R $USER:$USER . && rm -rf build lib/micropython/ports/esp32/build-*`.
- **`clean` is its own command**, not a modifier. Run it separately.
- Build from a fresh terminal with no ESP-IDF activated (CONFIRM this matches how your working build was run):

```bash
unset IDF_PATH IDF_TOOLS_PATH IDF_PYTHON_ENV_PATH
cd ~/knob-dev/lvgl_micropython
python3 make.py esp32 clean          # only after a failed build or a config change
```

```bash
python3 make.py esp32 \
  --enable-uart-repl=y --enable-cdc-repl=y --enable-jtag-repl=n \
  --uart-repl-bitrate=115200 \
  --flash-size=16 \
  BOARD=ESP32_GENERIC_S3 BOARD_VARIANT=SPIRAM_OCT \
  DISPLAY=st77916 INDEV=cst816s 2>&1 | tee build.log
```

> **CONFIRM flash size.** The chip reports 16 MB, so `--flash-size=16` is the right value.
> If your working build used `--flash-size=8`, keep 8 here and in step 4 (`--flash_size 8MB`).

The build prints the path of the finished image at the end, for example:

```
build/lvgl_micropy_ESP32_GENERIC_S3-SPIRAM_OCT-16.bin     # CONFIRM exact name
```

Save a copy of the image you flash (add the date), so you can re-flash without rebuilding.

---

## 4. Flash

The ESP32-S3 uses native USB, so the port can vanish and reappear on reset. If the board
isn't detected: hold BOOT, tap RESET, release BOOT, then retry.

```bash
ls /dev/ttyACM*
python3 -m esptool --chip esp32s3 -p /dev/ttyACM0 -b 460800 \
  --before default_reset --after hard_reset write_flash \
  --flash_mode dio --flash_size 16MB --flash_freq 80m \
  --erase-all 0x0 build/lvgl_micropy_ESP32_GENERIC_S3-SPIRAM_OCT-16.bin   # CONFIRM name
```

`--erase-all` wipes the whole flash **including the filesystem**. Everything in step 5 must
be copied back afterwards.

---

## 5. Copy the application files

Everything the board runs lives in `board/` in this repo:

| File in `board/` | On the board as | What it is |
|---|---|---|
| `_st77916_init.py` | `/_st77916_init.py` | The knob's panel init table (from Waveshare's demo). **Must be on the filesystem** - the built-in one is for a different panel tuning and leaves the screen black. Keep the known-good copy from your board backup (step 7) here. |
| `main.py` | `/main.py` | Hardware layer (display, touch, knob); hands off to myBoot |
| `myBoot.py` | `/myBoot.py` | Navigation and app launcher |
| `hid.py` | `/hid.py` | USB HID media keys (used only in PC mode) |
| `wifi.py` | `/wifi.py` | Wi-Fi scan and connect |
| `creds.py` | `/creds.py` | Looks up secrets; replaces `"$name"` values in the config |
| `miniyaml.py` | `/miniyaml.py` | Small YAML reader for the config (MicroPython has none) |
| `net.py` | `/net.py` | HTTP client and worker thread shared by the media backends |
| `ma.py` | `/ma.py` | Music Assistant backend (HTTP `/api`) |
| `ha.py` | `/ha.py` | Home Assistant backend (REST `/api/states`, `/api/services`) |
| `secrets.json` (**not in git**) | `/secrets.json` | Your Wi-Fi networks. Create it from `secrets.example.json`; `deploy.sh` copies it if present. |
| `boot.py` | `/boot.py` | At boot, starts HID if the `/as_hid` flag exists |
| `apps/sliders_demo.py` | `/apps/sliders_demo.py` | Demo app |
| `apps/pc_volume.py` | `/apps/pc_volume.py` | PC control app (PC mode) |
| `apps/media.py` | `/apps/media.py` | Media app: volume ring, now playing, speaker/TV switching. Backend per config entry. |
| `config.yml` (**keep out of the public repo**) | `/config.yml` | Areas and apps, in YAML. Create it from `config.example.yml`; without it the built-in default is used. Later this comes from the private config repo. |

After a reflash, wait for the port (`ls /dev/ttyACM*`), then from the repo root:

```bash
./board/deploy.sh                 # or: PORT=/dev/ttyACM1 ./board/deploy.sh
```

The script installs the `usb-device-hid` package (needs internet on your computer), copies
every file, and copies `boot.py` **last**. Unplug and replug the board to boot it.

---

## 6. Verify

Open the console: `mpremote connect /dev/ttyACM0 repl` (Ctrl-] to exit). A good boot prints:

```
knob init
init done
Chip ID: 0xb6
Touch version: 0
Proj ID: 0x40
FW Version: 0x3
lvgl running, free mem: 80xxxxx
```

The screen shows "Where are you?" with Living room, Bedroom and Tesla. Tapping Living room, then
Sliders demo, then turning the knob moves the selected slider.

---

## 7. Back up what is on the board before any reflash

```bash
mkdir -p ~/knob-dev/backup && cd ~/knob-dev/backup
mpremote connect /dev/ttyACM0 fs cp :main.py main.py
mpremote connect /dev/ttyACM0 fs cp :myBoot.py myBoot.py
mpremote connect /dev/ttyACM0 fs cp :_st77916_init.py _st77916_init.py
mpremote connect /dev/ttyACM0 fs cp -r :apps .
```

Do this once now. The `_st77916_init.py` on the board is the file known to work; keep it as the reference.
(`cp -r` needs a recent mpremote; if it errors, copy `apps/sliders_demo.py` and any other app files one by one.)

---

## 8. Why the code looks the way it does

Each of these cost real time to find. If you simplify any of them the screen breaks.

1. **Manual panel reset (GPIO21), then `reset_pin=None`.** The driver's own reset handling left the panel dead; after a manual low pulse it came alive.
2. **Init table on the filesystem.** The knob needs Waveshare's init values; the repo's built-in table is tuned for another panel.
3. **Half-height PSRAM+DMA buffers (360 x 180 x 2).** A full-frame buffer fails with `OSError: 257` (out of memory in the SPI driver) on ESP-IDF 5.5.1.
4. **`ST77916` subclass with a fixed name.** The base driver builds the init-module name from the class name, so the subclass must stay `ST77916`. It also corrects the QSPI framing: the base class sends the per-flush window commands and the pixel write without the QSPI opcodes (`0x02` for commands, `0x32` for color), which gives black or snow. The override returns `0x32002C00` for the write.
5. **Silent `_flush_cb` override.** Same logic as the base class without its debug `print()` on every flush.
6. **`color_byte_order=BYTE_ORDER_BGR` and `rgb565_byte_swap=True`.** Matches this panel (verified on screen).
7. **Bus clock 80 MHz** worked with no glitches in testing; Waveshare's own demo uses 40 MHz. If you ever see snow or flicker, lower `LCD_FREQ` in `main.py`.
8. **Knob read with pin interrupts, not polling.** Sampling from a timer loses fast clicks (pulses shorter than the sampling interval). `main.py` counts pulses in hard IRQs on both edges and ignores pulses shorter than `MIN_PULSE_US` (3 ms), which are blips on GPIO8 when GPIO7 releases. Lower it if fast turns lose clicks; raise it for ghost clicks.
9. **HID key-up must be sent on a later tick than the key-down.** Sent back to back from one callback, the key-up never reached the host, the key looked held, and the OS auto-repeated it (one click ramped the volume to max). `hid.py` queues presses and `hw.add_tick(hid.service)` sends one report per tick.
10. **Wi-Fi connect is a state machine on the 10 ms tick** so the UI never freezes; only the scan blocks (a second or two). The ESP32-S3 is 2.4 GHz only: a 5 GHz-only network never appears.
11. **Config is YAML, read by `miniyaml.py`.** It supports the subset the config uses and rejects the rest (duplicate keys, tabs, anchors, multi-line scalars) with a line number, which is also shown on the knob. Write `true`/`false`, not yes/no. Home Assistant and Music Assistant are different backends: Music Assistant targets use `player_id`, Home Assistant targets use `entity_id`.
12. **Never compare `time.ticks_ms()` against 0.** `ticks_diff` is signed and wraps after about 6 days of uptime, so initialise timers with `ticks_add(ticks_ms(), -N)`.

---

## 9. Troubleshooting

| Symptom | Cause / fix |
|---|---|
| `OSError: [Errno 5] Input/output error` from mpremote | The board dropped off USB (reset or crash). Wait a few seconds, check `ls /dev/ttyACM*`, retry. |
| Strange errors on the next `mpremote run` after a traceback | Leftover state from the crash. **Unplug and replug the board** (sometimes twice). |
| `mpremote: command not found` | `pipx ensurepath`, then open a new terminal. |
| Permission denied on `/dev/ttyACM0` | `sudo usermod -aG dialout $USER`, log out and back in. Do not use sudo with mpremote. |
| Black screen, backlight on | Init table missing or wrong: check `/_st77916_init.py` exists on the board (`mpremote connect /dev/ttyACM0 fs ls`). |
| Black screen, no backlight | The script crashed before the display setup. Replug the board, then run `mpremote connect /dev/ttyACM0 run board/main.py` from your computer to see the traceback. |
| `ImportError: no module named '_knobdisplay_init'` | The display subclass was renamed. It must be called `ST77916`. |
| Board misbehaves at boot after an edit | `mpremote connect /dev/ttyACM0 fs rm :main.py`, replug, fix the file, copy it again. |
| After "Reboot as HID" the knob comes back in normal mode | HID startup failed and `boot.py` cleaned up on purpose. Read why: `mpremote connect /dev/ttyACM0 fs cat :hid_log.txt`. |
| Stuck in PC (HID) mode | `mpremote connect /dev/ttyACM0 fs rm :as_hid`, then replug. The serial port stays available in HID mode. |
| Volume key "sticks" and ramps to max | A key-up report was not delivered. HID key-ups must be sent from a later tick (`hw.add_tick(hid.service)`), never in the same callback as the key-down. |
| Build: `Permission denied` on `CMakeCache.txt` | A build was run with sudo. See the fix in step 3. |

---

## 10. Not covered yet

Wi-Fi connect (`wifi.py`, `secrets.json`) and the Music Assistant app are built; `tools/ma_probe.py` and `tools/ha_probe.py` (run on your computer) list your Music Assistant players and Home Assistant media players and show what the knob would display. After any change to `board/`, run `python3 tests/test_board.py` on your computer (MicroPython-only parts are faked; install PyYAML to also compare the YAML reader against it). Config download from git and the recovery wipe are still to be built. When they exist,
add here: where `secrets.json` lives and what goes in it, the two repo URLs, and how to
re-provision a wiped board.
