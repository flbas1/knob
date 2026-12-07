"""Run ON the knob (display running) to find out how your LVGL accepts an encoded image.

    mpremote connect /dev/ttyACM0 fs cp tools/art_probe.py :art_probe.py
    mpremote connect /dev/ttyACM0 repl
    (press Ctrl-D, wait for the menu, then at the >>> prompt:)
    >>> import art_probe

It uses two tiny built-in test images (16x16 baseline JPEG and 16x16 PNG), so it needs no network.
Each line shows the width LVGL reports after set_src(): a width above 0 means LVGL understood
the image. At the end it lists the attempts that worked. Replug the knob afterwards (the probe
leaves a few invisible objects on the screen).
"""
import lvgl as lv

JPG = b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xdb\x00C\x00\x05\x03\x04\x04\x04\x03\x05\x04\x04\x04\x05\x05\x05\x06\x07\x0c\x08\x07\x07\x07\x07\x0f\x0b\x0b\t\x0c\x11\x0f\x12\x12\x11\x0f\x11\x11\x13\x16\x1c\x17\x13\x14\x1a\x15\x11\x11\x18!\x18\x1a\x1d\x1d\x1f\x1f\x1f\x13\x17"$"\x1e$\x1c\x1e\x1f\x1e\xff\xdb\x00C\x01\x05\x05\x05\x07\x06\x07\x0e\x08\x08\x0e\x1e\x14\x11\x14\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\x1e\xff\xc0\x00\x11\x08\x00\x10\x00\x10\x03\x01\x11\x00\x02\x11\x01\x03\x11\x01\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xc4\x00\xb5\x10\x00\x02\x01\x03\x03\x02\x04\x03\x05\x05\x04\x04\x00\x00\x01}\x01\x02\x03\x00\x04\x11\x05\x12!1A\x06\x13Qa\x07"q\x142\x81\x91\xa1\x08#B\xb1\xc1\x15R\xd1\xf0$3br\x82\t\n\x16\x17\x18\x19\x1a%&\'()*456789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa\xff\xc4\x00\x1f\x01\x00\x03\x01\x01\x01\x01\x01\x01\x01\x01\x01\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xc4\x00\xb5\x11\x00\x02\x01\x02\x04\x04\x03\x04\x07\x05\x04\x04\x00\x01\x02w\x00\x01\x02\x03\x11\x04\x05!1\x06\x12AQ\x07aq\x13"2\x81\x08\x14B\x91\xa1\xb1\xc1\t#3R\xf0\x15br\xd1\n\x16$4\xe1%\xf1\x17\x18\x19\x1a&\'()*56789:CDEFGHIJSTUVWXYZcdefghijstuvwxyz\x82\x83\x84\x85\x86\x87\x88\x89\x8a\x92\x93\x94\x95\x96\x97\x98\x99\x9a\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa\xff\xda\x00\x0c\x03\x01\x00\x02\x11\x03\x11\x00?\x00\xf1\x9d\x0b\xc2\x9fw\xf7\x7f\xa5}\xd6+3\xf39\xb2,\xe7mN\xf7B\xf0\xa7\xdd\xfd\xdf\xe9_9\x8a\xcc\xfc\xcf\xd9\xb2,\xe7mN\xefB\xf0\xa7\xdd\xfd\xdf\xe9_=\x8a\xcc\xfc\xcf\xe4<\x8b8\xdbS\xbd\xd0\xbc)\xf7\x7fu\xfaW\xceb\xb3?3\xf6l\x8b8\xdbS\xff\xd9'
PNG = b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x10\x00\x00\x00\x10\x08\x02\x00\x00\x00\x90\x91h6\x00\x00\x00\x1dIDATx\x9ccd`h\x10`` \x1e\xb10\x080\x90\x04F5\x8cj\x18:\x1a\x00\x1e\n\x02\x9e\xe4\xaan\x08\x00\x00\x00\x00IEND\xaeB`\x82'

MAGIC = getattr(lv, "IMAGE_HEADER_MAGIC", None)
RAW = getattr(lv.COLOR_FORMAT, "RAW", None)
_keep = []          # LVGL only points at descriptors and data, so keep them alive
WORKS = []


def variants(data):
    n = len(data)
    out = [("plain", lambda: lv.image_dsc_t({"data_size": n, "data": data}))]
    if RAW is not None:
        out.append(("header cf=RAW", lambda: lv.image_dsc_t({"header": {"cf": RAW}, "data_size": n, "data": data})))
    if MAGIC is not None:
        out.append(("header magic", lambda: lv.image_dsc_t({"header": {"magic": MAGIC}, "data_size": n, "data": data})))
        if RAW is not None:
            out.append(("header magic+RAW", lambda: lv.image_dsc_t(
                {"header": {"magic": MAGIC, "cf": RAW}, "data_size": n, "data": data})))

    def attrs():
        d = lv.image_dsc_t()
        d.data = data
        d.data_size = n
        if MAGIC is not None:
            d.header.magic = MAGIC
        if RAW is not None:
            d.header.cf = RAW
        return d
    out.append(("attribute assignment", attrs))
    return out


def attempt(stage, kind, label, make):
    try:
        src = make()
        _keep.append(src)
        img = lv.image(lv.screen_active())
        img.set_style_opa(0, 0)
        _keep.append(img)
        img.set_src(src)
        w = img.get_src_width()
        print("  %-8s %-22s width %s" % (kind, label, w))
        if w and w > 0:
            WORKS.append("%s: %s %s" % (stage, kind, label))
    except Exception as e:
        print("  %-8s %-22s EXCEPTION %s" % (kind, label, e))


def run(stage):
    print("--- %s ---" % stage)
    for kind, data in (("JPEG", JPG), ("PNG", PNG)):
        for label, make in variants(data):
            attempt(stage, kind, label, make)


print("IMAGE_HEADER_MAGIC =", MAGIC, "  COLOR_FORMAT.RAW =", RAW)
print("image_header_t fields:", [n for n in dir(lv.image_header_t) if not n.startswith("_")])
print("image_dsc_t fields:   ", [n for n in dir(lv.image_dsc_t) if not n.startswith("_")])

run("as the app does it")

print("--- calling lv.tjpgd_init() and lv.lodepng_init() ---")
for name in ("tjpgd_init", "lodepng_init"):
    try:
        getattr(lv, name)()
        print("  %s() ok" % name)
    except Exception as e:
        print("  %s() EXCEPTION %s" % (name, e))
run("after the decoder init calls")

print("--- file route ---")
try:
    with open("/probe.jpg", "wb") as f:
        f.write(JPG)
    import fs_driver
    drv = lv.fs_drv_t()
    fs_driver.fs_register(drv, "S")
    _keep.append(drv)
    for path in ("S:/probe.jpg", "S:probe.jpg"):
        attempt("file", "JPEG", path, lambda p=path: p)
except ImportError:
    print("  no fs_driver module (the file route is not available)")
except Exception as e:
    print("  file route EXCEPTION %s" % e)

print("\nWORKED:", WORKS if WORKS else "nothing - paste this whole output")
