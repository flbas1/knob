"""Zero-dependency YAML/JSON config loader for PC and MicroPython."""

try:
    import ujson as json
except ImportError:
    import json


def _parse_scalar(val):
    """Convert a YAML scalar string into Python bool, int, float, None, or str."""
    val = val.strip()
    if not val or val in ("null", "Null", "NULL", "~"):
        return None
    if val in ("true", "True", "TRUE"):
        return True
    if val in ("false", "False", "FALSE"):
        return False
    if (val.startswith('"') and val.endswith('"')) or (
        val.startswith("'") and val.endswith("'")
    ):
        return val[1:-1]
    try:
        return int(val)
    except ValueError:
        pass
    try:
        return float(val)
    except ValueError:
        pass
    return val


def _strip_comment(line):
    """Strip # comments outside of single/double quotes."""
    in_quote = None
    for idx, ch in enumerate(line):
        if ch in ('"', "'"):
            if in_quote is None:
                in_quote = ch
            elif in_quote == ch:
                in_quote = None
        elif ch == "#" and in_quote is None:
            return line[:idx]
    return line


def parse_yaml(text):
    """Parse a clean subset of YAML (mappings, sequences, scalars) without external deps."""
    tokens = []
    for raw in text.splitlines():
        cleaned = _strip_comment(raw).rstrip()
        if not cleaned.strip():
            continue
        indent = len(cleaned) - len(cleaned.lstrip(" "))
        tokens.append((indent, cleaned.lstrip(" ")))

    if not tokens:
        return {}

    def _parse_block(idx, min_indent):
        if idx >= len(tokens):
            return None, idx

        indent, content = tokens[idx]
        if content.startswith("- "):
            return _parse_list(idx, indent)
        return _parse_dict(idx, indent)

    def _parse_list(idx, list_indent):
        result = []
        while idx < len(tokens):
            indent, content = tokens[idx]
            if indent < list_indent or not content.startswith("- "):
                break
            if indent > list_indent:
                break

            item_text = content[2:].strip()
            if not item_text:
                val, idx = _parse_block(idx + 1, list_indent + 1)
                result.append(val)
            elif ":" in item_text and (
                item_text.endswith(":") or ": " in item_text
            ):
                # Inline dict starting on the '- key: val' line
                item_dict = {}
                key, rest = _split_kv(item_text)
                if rest:
                    item_dict[key] = _parse_scalar(rest)
                    idx += 1
                else:
                    val, idx = _parse_block(idx + 1, list_indent + 2)
                    item_dict[key] = val

                # Consume remaining keys indented past the '- '
                if idx < len(tokens) and tokens[idx][0] > list_indent and not tokens[idx][1].startswith("- "):
                    extra, idx = _parse_dict(idx, tokens[idx][0])
                    if isinstance(extra, dict):
                        item_dict.update(extra)
                result.append(item_dict)
            else:
                result.append(_parse_scalar(item_text))
                idx += 1
        return result, idx

    def _parse_dict(idx, dict_indent):
        result = {}
        while idx < len(tokens):
            indent, content = tokens[idx]
            if indent < dict_indent or content.startswith("- "):
                break
            if indent > dict_indent:
                break

            key, rest = _split_kv(content)
            if rest:
                result[key] = _parse_scalar(rest)
                idx += 1
            else:
                if idx + 1 < len(tokens) and tokens[idx + 1][0] > dict_indent:
                    val, idx = _parse_block(idx + 1, dict_indent + 1)
                elif idx + 1 < len(tokens) and tokens[idx + 1][0] == dict_indent and tokens[idx + 1][1].startswith("- "):
                    val, idx = _parse_list(idx + 1, dict_indent)
                else:
                    val = {}
                    idx += 1
                result[key] = val
        return result, idx

    def _split_kv(text):
        pos = text.find(":")
        if pos == -1:
            return text.strip(), ""
        key = text[:pos].strip()
        if (key.startswith('"') and key.endswith('"')) or (
            key.startswith("'") and key.endswith("'")
        ):
            key = key[1:-1]
        rest = text[pos + 1 :].strip()
        return key, rest

    parsed, _ = _parse_block(0, 0)
    return parsed if parsed is not None else {}


def load_data_file(path):
    """Load a .json, .yml, or .yaml file into Python dicts/lists."""
    with open(path, "r") as f:
        raw = f.read()

    stripped = raw.lstrip()
    if path.endswith(".json") or stripped.startswith("{") or stripped.startswith("["):
        return json.loads(raw)
    return parse_yaml(raw)


def normalize_config(data):
    """Normalize config.yml structure so every area maps to a list of entity dicts."""
    areas = data.get("areas", {})
    normalized = {}
    for area_name, entries in areas.items():
        if isinstance(entries, dict):
            normalized[area_name] = [entries]
        elif isinstance(entries, list):
            normalized[area_name] = entries
        else:
            normalized[area_name] = []
    apps = data.get("apps", [])
    if not isinstance(apps, list):
        apps = []
    return {"areas": normalized, "apps": apps}


def extract_provider_secrets(data):
    """Extract {provider_type: provider_config} from secrets.yml / secrets.json."""
    providers = {}

    # Format 1: {"items": [{"providers": [{"type": "HA", ...}]}]}
    items = data.get("items")
    if isinstance(items, list):
        for item in items:
            if isinstance(item, dict):
                for p in item.get("providers", []):
                    ptype = p.get("type")
                    if ptype:
                        providers[ptype] = p

    # Format 2: {"providers": [{"type": "HA", ...}]} or {"providers": {"HA": {...}}}
    direct = data.get("providers")
    if isinstance(direct, list):
        for p in direct:
            ptype = p.get("type")
            if ptype:
                providers[ptype] = p
    elif isinstance(direct, dict):
        for ptype, cfg in direct.items():
            providers[ptype] = cfg

    return providers
