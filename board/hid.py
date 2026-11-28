"""USB HID (consumer control) for the knob. Started from boot.py when /as_hid exists.

Needs the micropython-lib package:  mpremote connect /dev/ttyACM0 mip install usb-device-hid

A key press is two reports: usage code down, then 0 (up). Presses are queued by
press() and sent one report per service() call. service() must be called from a
tick (hw.add_tick(hid.service)), never from the same callback as press(), so each
report can finish before the next is submitted.
"""
import time
import usb.device
from usb.device.hid import HIDInterface

# HID Usage Tables, Consumer page (0x0C)
VOL_UP = 0xE9
VOL_DOWN = 0xEA
MUTE = 0xE2
PLAY_PAUSE = 0xCD
NEXT = 0xB5
PREV = 0xB6

MIN_GAP_MS = 8          # minimum time between reports
MAX_QUEUE = 60          # cap on queued presses

# Report descriptor: one 16-bit consumer usage code per report (0 = release).
_DESC = bytes((
    0x05, 0x0C,        # Usage Page (Consumer)
    0x09, 0x01,        # Usage (Consumer Control)
    0xA1, 0x01,        # Collection (Application)
    0x15, 0x00,        #   Logical Minimum (0)
    0x26, 0xFF, 0x03,  #   Logical Maximum (0x3FF)
    0x19, 0x00,        #   Usage Minimum (0)
    0x2A, 0xFF, 0x03,  #   Usage Maximum (0x3FF)
    0x75, 0x10,        #   Report Size (16)
    0x95, 0x01,        #   Report Count (1)
    0x81, 0x00,        #   Input (Data, Array, Absolute)
    0xC0,              # End Collection
))


class _ConsumerControl(HIDInterface):
    def __init__(self):
        super().__init__(_DESC, interface_str="Knob media keys")


cc = None
active = False

_usage = 0              # key being repeated
_queue = 0              # presses still to send
_down = False           # True between key-down and key-up
_last_ms = 0


def start():
    """Register the HID interface. builtin_driver=True keeps the serial REPL
    available; never remove it."""
    global cc, active
    cc = _ConsumerControl()
    usb.device.get().init(cc, builtin_driver=True)
    active = True


def connected():
    """True once the host has configured the HID interface."""
    return cc is not None and cc.is_open()


def press(usage, n=1):
    """Queue n presses of one consumer key. A different key than the one queued
    replaces what hasn't been sent yet (the user reversed direction)."""
    global _usage, _queue
    if cc is None:
        return False
    if _queue and usage != _usage:
        _queue = 0
    _usage = usage
    _queue += n
    if _queue > MAX_QUEUE:
        _queue = MAX_QUEUE
    return True


def _send(data):
    return cc.send_report(data) is not False    # False = busy / not sent; retry next tick


def service():
    """Call every tick. Sends at most one report: a key-down, or the pending key-up."""
    global _queue, _down, _last_ms
    if cc is None:
        return
    now = time.ticks_ms()
    if time.ticks_diff(now, _last_ms) < MIN_GAP_MS:
        return
    if _down:
        if _send(b"\x00\x00"):
            _down = False
            _last_ms = now
    elif _queue > 0:
        if _send(_usage.to_bytes(2, "little")):
            _down = True
            _queue -= 1
            _last_ms = now
