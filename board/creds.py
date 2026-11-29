"""Secrets for the knob: /secrets.json on the board (never in git).

Config values written as "$name" are replaced with the secret of that name when an app
is launched, so config files (which live in git) can say "token": "$ma_token".
"""
import json

_cache = None


def _load():
    global _cache
    if _cache is None:
        try:
            with open("/secrets.json") as f:
                _cache = json.load(f)
        except (OSError, ValueError):
            _cache = {}
        if not isinstance(_cache, dict):
            _cache = {}
    return _cache


def get(name, default=None):
    return _load().get(name, default)


def resolve(value):
    """Return value with every "$name" string (also inside dicts and lists) replaced."""
    if isinstance(value, str):
        if value.startswith("$"):
            return get(value[1:], "")
        return value
    if isinstance(value, dict):
        return {k: resolve(v) for k, v in value.items()}
    if isinstance(value, list):
        return [resolve(v) for v in value]
    return value
