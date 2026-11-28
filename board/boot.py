# boot.py - runs before main.py.
# If /as_hid exists, register as a USB HID device now (before the host settles on
# an identity). If that fails, log the error, clear the flag and reset, so the
# knob always comes back in normal mode instead of looping.
import os
import sys


def _flag_set():
    try:
        os.stat("/as_hid")
        return True
    except OSError:
        return False


if _flag_set():
    try:
        import hid
        hid.start()
    except Exception as e:
        try:
            with open("/hid_log.txt", "w") as f:
                sys.print_exception(e, f)
        except Exception:
            pass
        try:
            os.remove("/as_hid")
        except OSError:
            pass
        import machine
        machine.reset()
