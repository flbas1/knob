"""Unified, MicroPython-compatible plugin discovery for providers and entities."""

import os


def _resolve_import_prefix(subpackage):
    """Return ('knob.<subpackage>' or '<subpackage>') depending on sys.path."""
    try:
        __import__("knob." + subpackage)
        return "knob." + subpackage
    except ImportError:
        return subpackage


def discover_plugins(directory, subpackage, base_class, type_attr):
    """Scan a directory for .py modules and register subclasses by type_attr.

    Works on both CPython and MicroPython (uses os.listdir + __import__).
    """
    registry = {}
    prefix = _resolve_import_prefix(subpackage)

    try:
        entries = os.listdir(directory)
    except OSError:
        return registry

    for filename in sorted(entries):
        if not filename.endswith(".py"):
            continue
        if filename.startswith("_") or filename in ("base.py", "discovery.py"):
            continue

        mod_name = filename[:-3]
        full_name = prefix + "." + mod_name
        try:
            mod = __import__(full_name, None, None, [mod_name])
        except Exception as exc:
            print("Warning: could not load %s: %s" % (full_name, exc))
            continue

        for attr_name in dir(mod):
            obj = getattr(mod, attr_name)
            if (
                isinstance(obj, type)
                and issubclass(obj, base_class)
                and obj is not base_class
            ):
                key = getattr(obj, type_attr, None)
                if key:
                    registry[key] = obj

    return registry
