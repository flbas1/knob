#!/usr/bin/env bash
# Copy the board/ files to the knob.
#   ./board/deploy.sh                  (from the repo root)
#   PORT=/dev/ttyACM1 ./board/deploy.sh
# boot.py goes last, so a half-copied board never boots into a half-installed state.
set -e
PORT="${PORT:-/dev/ttyACM0}"
cd "$(dirname "$0")"
MP="mpremote connect $PORT"

[ -f _st77916_init.py ] || { echo "missing board/_st77916_init.py (copy the known-good one from the board backup)"; exit 1; }

$MP mip install usb-device-hid || echo "WARNING: mip install failed - HID mode will not work until usb-device-hid is installed"
$MP fs mkdir :apps 2>/dev/null || true
$MP fs cp _st77916_init.py :_st77916_init.py
$MP fs cp hid.py :hid.py
$MP fs cp wifi.py :wifi.py
$MP fs cp creds.py :creds.py
$MP fs cp miniyaml.py :miniyaml.py
$MP fs cp net.py :net.py
$MP fs cp ma.py :ma.py
$MP fs cp ha.py :ha.py
$MP fs cp myBoot.py :myBoot.py
$MP fs cp apps/sliders_demo.py :apps/sliders_demo.py
$MP fs cp apps/pc_volume.py :apps/pc_volume.py
$MP fs cp apps/media.py :apps/media.py
if [ -f secrets.json ]; then
  $MP fs cp secrets.json :secrets.json
else
  echo "note: no board/secrets.json - Wi-Fi will be skipped (copy secrets.example.json to secrets.json and edit it)"
fi
if [ -f config.yml ]; then
  $MP fs cp config.yml :config.yml
elif [ -f config.json ]; then
  $MP fs cp config.json :config.json
else
  echo "note: no board/config.yml - using the built-in default config (copy config.example.yml to config.yml and edit it)"
fi
$MP fs cp main.py :main.py
$MP fs cp boot.py :boot.py
echo "done - unplug and replug the knob"
