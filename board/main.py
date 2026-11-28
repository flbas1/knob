import sys
import gc
import lcd_bus
import lvgl as lv
import st77916
import machine
import time
import i2c
import cst816s
import task_handler

LCD_FREQ = 80000000     # worked at 80 MHz; Waveshare's own demo uses 40 MHz
CW_PIN = 8              # GPIO8 = clockwise click, GPIO7 = anticlockwise click
CCW_PIN = 7

lv.init()

# --- Manual hardware reset (the driver's own reset left the panel dead) ---
rst = machine.Pin(21, machine.Pin.OUT)
rst.value(1)
time.sleep_ms(20)
rst.value(0)
time.sleep_ms(50)
rst.value(1)
time.sleep_ms(200)

spi_bus = machine.SPI.Bus(host=1, sck=13, quad_pins=(15, 16, 17, 18))

display_bus = lcd_bus.SPIBus(
    spi_bus=spi_bus,
    dc=-1,
    freq=LCD_FREQ,
    cs=14,
    quad=True,
)

# Half-height buffers: a full-frame buffer gives OSError 257 on IDF 5.5.1
fb1 = display_bus.allocate_framebuffer(360 * 180 * 2, lcd_bus.MEMORY_SPIRAM | lcd_bus.MEMORY_DMA)
fb2 = display_bus.allocate_framebuffer(360 * 180 * 2, lcd_bus.MEMORY_SPIRAM | lcd_bus.MEMORY_DMA)

_QSPI_RAMWR = 0x32002C00   # opcode 0x32 (color write) + command 0x2C


# NOTE: the class must be named ST77916 - the base driver derives the name of
# its init module (_st77916_init) from the class name.
class ST77916(st77916.ST77916):
    """Applies QSPI framing to the per-flush window commands, and flushes
    without the base class's debug print."""

    def _set_memory_location(self, x1, y1, x2, y2):
        self.set_params(0x2A, memoryview(bytearray(
            [(x1 >> 8) & 0xFF, x1 & 0xFF, (x2 >> 8) & 0xFF, x2 & 0xFF])))
        self.set_params(0x2B, memoryview(bytearray(
            [(y1 >> 8) & 0xFF, y1 & 0xFF, (y2 >> 8) & 0xFF, y2 & 0xFF])))
        return _QSPI_RAMWR

    def _dummy_set_memory_location(self, *_, **__):
        return _QSPI_RAMWR

    def _flush_cb(self, _, area, color_p):
        x1 = area.x1 + self._offset_x
        x2 = area.x2 + self._offset_x
        y1 = area.y1 + self._offset_y
        y2 = area.y2 + self._offset_y

        size = (
            (x2 - x1 + 1) *
            (y2 - y1 + 1) *
            lv.color_format_get_size(self._color_space)
        )

        cmd = self._set_memory_location(x1, y1, x2, y2)
        data_view = color_p.__dereference__(size)

        self._data_bus.tx_color(cmd, data_view, x1, y1, x2, y2,
                                self._rotation, self._disp_drv.flush_is_last())


display = ST77916(
    data_bus=display_bus,
    frame_buffer1=fb1,
    frame_buffer2=fb2,
    display_width=360,
    display_height=360,
    reset_pin=None,
    color_space=lv.COLOR_FORMAT.RGB565,
    color_byte_order=st77916.BYTE_ORDER_BGR,
    rgb565_byte_swap=True,
)

display.set_power(True)
display.init()
print("init done")


def _p(cmd, *data):
    b = bytearray(data)
    display.set_params(cmd, memoryview(b))


# Clear the panel's RAM to black
_p(0xF0, 0x00)
_p(0x2A, 0x00, 0x00, 0x01, 0x67)
_p(0x2B, 0x00, 0x00, 0x01, 0x67)
_p(0x4D, 0x00)
_p(0x4E, 0x00)
_p(0x4F, 0x00)
_p(0x4C, 0x01)
time.sleep_ms(50)
_p(0x4C, 0x00)

# Backlight on GPIO47 as PWM
backlight = machine.PWM(machine.Pin(47), freq=1000, duty_u16=65535)

# --- Touch ---
i2c_bus = i2c.I2C.Bus(host=0, scl=12, sda=11, freq=300000, use_locks=False)
touch_dev = i2c.I2C.Device(bus=i2c_bus, dev_id=cst816s.I2C_ADDR, reg_bits=cst816s.BITS)
indev = cst816s.CST816S(touch_dev)

# --- Knob: two-way pulse switch, not a quadrature encoder ---
knob_cw = machine.Pin(CW_PIN, machine.Pin.IN, machine.Pin.PULL_UP)
knob_ccw = machine.Pin(CCW_PIN, machine.Pin.IN, machine.Pin.PULL_UP)


class Hw:
    """What every app gets. Apps draw into hw.root and register a knob handler."""

    def __init__(self, display, screen, root):
        self.display = display
        self.screen = screen
        self.root = root            # 360x360 container that apps draw into
        self._knob_handler = None   # called with +1 / -1 per knob click

    def set_backlight(self, percent):
        backlight.duty_u16(int(65535 * percent / 100))

    def set_knob_handler(self, fn):
        self._knob_handler = fn

    def reset_root(self):
        """Clear everything an app drew, drop its knob handler, return the root."""
        self._knob_handler = None
        self.root.clean()
        return self.root

    def knob(self, delta):
        handler = self._knob_handler
        if handler is not None:
            handler(delta)


# --- Root container that apps draw into ---
scr = lv.screen_active()
scr.set_style_bg_color(lv.color_hex(0x000000), 0)

root = lv.obj(scr)
root.set_size(360, 360)
root.set_pos(0, 0)
root.set_style_bg_color(lv.color_hex(0x000000), 0)
root.set_style_border_width(0, 0)
root.set_style_pad_all(0, 0)
root.set_style_radius(0, 0)

hw = Hw(display, scr, root)

# Click detection, polled every 10 ms from an LVGL timer (keeps LVGL calls out of
# interrupt context). A click counts when a pin reads low on two consecutive
# samples, which rejects the ~1 ms blips seen on GPIO8; it re-arms once the pin
# goes high again.
knob = {"cw_low": 0, "ccw_low": 0, "cw_armed": True, "ccw_armed": True}


def poll_knob(timer):
    for name, pin, delta in (("cw", knob_cw, 1), ("ccw", knob_ccw, -1)):
        low_key = name + "_low"
        armed_key = name + "_armed"
        if pin.value() == 0:
            knob[low_key] += 1
            if knob[low_key] >= 2 and knob[armed_key]:
                knob[armed_key] = False
                try:
                    hw.knob(delta)
                except Exception as e:      # a buggy app must not kill the loop
                    sys.print_exception(e)
        else:
            knob[low_key] = 0
            knob[armed_key] = True


knob_timer = lv.timer_create(poll_knob, 10, None)   # keep a reference

# --- Hand off to myBoot (build the first screen BEFORE starting TaskHandler) ---
try:
    import myBoot
    myBoot.run(hw)
except Exception as e:
    sys.print_exception(e)
    err = lv.label(root)
    err.set_text("myBoot error:\n" + str(e)[:60])
    err.set_style_text_color(lv.color_hex(0xFFFFFF), 0)
    err.align(lv.ALIGN.CENTER, 0, 0)

gc.collect()
th = task_handler.TaskHandler()
print("lvgl running, free mem:", gc.mem_free())
