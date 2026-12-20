#!/usr/bin/env bash
# Deploy gemini/ plugin framework + board/ hardware shell to the ESP32-S3 knob.
#   ./gemini/deploy.sh                  (from repo root or gemini/)
#   PORT=/dev/ttyACM1 ./gemini/deploy.sh
set -e
PORT="${PORT:-/dev/ttyACM0}"
GEMINI_DIR="$(cd "$(dirname "$0")" && pwd)"
BOARD_DIR="$(cd "$GEMINI_DIR/../board" && pwd)"
MP="mpremote connect $PORT"

[ -f "$BOARD_DIR/_st77916_init.py" ] || { echo "missing board/_st77916_init.py"; exit 1; }

$MP mip install usb-device-hid || echo "WARNING: mip install failed - HID mode will not work until usb-device-hid is installed"
$MP fs mkdir :apps 2>/dev/null || true
$MP fs mkdir :entities 2>/dev/null || true
$MP fs mkdir :providers 2>/dev/null || true
$MP fs mkdir :gui 2>/dev/null || true

# Proven hardware, HID & Wi-Fi shell from board/
$MP fs cp "$BOARD_DIR/_st77916_init.py" :_st77916_init.py
$MP fs cp "$BOARD_DIR/hid.py" :hid.py
$MP fs cp "$BOARD_DIR/apps/pc_volume.py" :apps/pc_volume.py
$MP fs cp "$BOARD_DIR/wifi.py" :wifi.py

# Core framework from gemini/
$MP fs cp "$GEMINI_DIR/config_loader.py" :config_loader.py
$MP fs cp "$GEMINI_DIR/discovery.py" :discovery.py
$MP fs cp "$GEMINI_DIR/factory.py" :factory.py
$MP fs cp "$GEMINI_DIR/myBoot.py" :myBoot.py

# Plugins
for dir in entities providers gui; do
  for f in "$GEMINI_DIR/$dir/"*.py; do
    base="$(basename "$f")"
    $MP fs cp "$f" ":$dir/$base"
  done
done

# Config (<ssid>.yml and/or fallback config.yml) & secrets
for cfg in "$GEMINI_DIR/"*.yml; do
  [ -f "$cfg" ] || continue
  base="$(basename "$cfg")"
  [ "$base" = "secrets.yml" ] && continue
  $MP fs cp "$cfg" ":$base"
done
if [ -f "$GEMINI_DIR/secrets.yml" ]; then
  $MP fs cp "$GEMINI_DIR/secrets.yml" :secrets.yml
fi
if [ -f "$BOARD_DIR/secrets.json" ]; then
  $MP fs cp "$BOARD_DIR/secrets.json" :secrets.json
fi

# Boot & main last
$MP fs cp "$BOARD_DIR/main.py" :main.py
$MP fs cp "$BOARD_DIR/boot.py" :boot.py

echo "done - unplug and replug the knob"
