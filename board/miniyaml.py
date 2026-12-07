"""A small YAML reader for the knob's config (MicroPython has no YAML library).

Supported: block mappings and sequences (spaces only), flow {a: b} and [a, b], plain,
'single' and "double" quoted scalars, true/false/null/~, integers and floats, comments,
and a leading '---'.

NOT supported (raises YamlError with the line number): anchors and aliases, tags,
multi-line scalars (| and >), several documents, tabs in indentation, duplicate keys.
Words such as yes/no/on/off are plain strings here (YAML 1.2), so write true/false.
"""


class YamlError(Exception):
    pass


def _strip_comment(s):
    q = None
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if q:
            if c == "\\" and q == '"':
                i += 1
            elif c == q:
                q = None
        elif c == '"' or c == "'":
            if i == 0 or s[i - 1] in " ,[{:":     # a quote only opens a string at a token start
                q = c
        elif c == "#" and (i == 0 or s[i - 1] == " "):
            return s[:i].rstrip()
        i += 1
    return s.rstrip()


def _prepare(text):
    out = []
    n = 0
    started = False
    for raw in text.split("\n"):
        n += 1
        line = raw.rstrip("\r")
        stripped = line.lstrip(" ")
        if not stripped:
            continue
        indent = len(line) - len(stripped)
        if stripped[0] == "\t":
            raise YamlError("line %d: tabs are not allowed for indentation" % n)
        body = _strip_comment(stripped)
        if not body:
            continue
        if body == "---":
            if started:
                raise YamlError("line %d: several documents are not supported" % n)
            continue
        if body == "...":
            continue
        started = True
        out.append((indent, body, n))
    return out


def _unquote(s):
    q = s[0]
    if len(s) < 2 or s[-1] != q:
        raise YamlError("unterminated quote: " + s[:20])
    body = s[1:-1]
    if q == "'":
        return body.replace("''", "'")
    out = []
    i = 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            i += 1
            e = body[i]
            if e == "n":
                out.append("\n")
            elif e == "t":
                out.append("\t")
            elif e in '"\\/':
                out.append(e)
            else:
                out.append("\\" + e)
        else:
            out.append(c)
        i += 1
    return "".join(out)


def _scalar(s):
    if not s:
        return None
    c = s[0]
    if c == '"' or c == "'":
        return _unquote(s)
    if c in "&*!|>%@`":
        raise YamlError("unsupported YAML syntax: " + s[:20])
    low = s.lower()
    if low == "true":
        return True
    if low == "false":
        return False
    if low == "null" or s == "~":
        return None
    try:
        return int(s)
    except ValueError:
        pass
    if (c.isdigit() or c in "+-.") and all(ch in "0123456789+-.eE" for ch in s):
        try:
            return float(s)
        except ValueError:
            pass
    return s


def _skip(s, i):
    while i < len(s) and s[i] == " ":
        i += 1
    return i


def _flow_text(s, i, stops):
    """A plain or quoted scalar inside {} or []; returns (value, next index)."""
    if s[i] == '"' or s[i] == "'":
        q = s[i]
        j = i + 1
        while j < len(s):
            if s[j] == "\\" and q == '"':
                j += 2
                continue
            if s[j] == q:
                if q == "'" and j + 1 < len(s) and s[j + 1] == "'":
                    j += 2
                    continue
                break
            j += 1
        if j >= len(s):
            raise YamlError("unterminated quote")
        return _unquote(s[i:j + 1]), j + 1
    j = i
    while j < len(s) and s[j] not in stops:
        j += 1
    return _scalar(s[i:j].strip()), j


def _flow(s, i):
    i = _skip(s, i)
    if i >= len(s):
        raise YamlError("unexpected end of flow collection")
    c = s[i]
    if c == "{":
        d = {}
        i = _skip(s, i + 1)
        while True:
            if i >= len(s):
                raise YamlError("unterminated { }")
            if s[i] == "}":
                return d, i + 1
            if s[i] == '"' or s[i] == "'":
                key, i = _flow_text(s, i, ":")
            else:
                j = i
                while j < len(s) and s[j] != ":":
                    j += 1
                key = s[i:j].strip()
                i = j
            i = _skip(s, i)
            if i >= len(s) or s[i] != ":":
                raise YamlError("expected ':' in { }")
            val, i = _flow(s, i + 1)
            if key in d:
                raise YamlError("duplicate key %r" % key)
            d[key] = val
            i = _skip(s, i)
            if i < len(s) and s[i] == ",":
                i = _skip(s, i + 1)
            elif i < len(s) and s[i] != "}":
                raise YamlError("expected ',' or '}'")
    if c == "[":
        out = []
        i = _skip(s, i + 1)
        while True:
            if i >= len(s):
                raise YamlError("unterminated [ ]")
            if s[i] == "]":
                return out, i + 1
            val, i = _flow(s, i)
            out.append(val)
            i = _skip(s, i)
            if i < len(s) and s[i] == ",":
                i = _skip(s, i + 1)
            elif i < len(s) and s[i] != "]":
                raise YamlError("expected ',' or ']'")
    return _flow_text(s, i, ",}]")


def _parse_inline(text, lineno):
    try:
        if text[0] == "{" or text[0] == "[":
            val, j = _flow(text, 0)
            if _skip(text, j) != len(text):
                raise YamlError("unexpected text after the closing bracket")
            return val
        return _scalar(text)
    except YamlError as e:
        raise YamlError("line %d: %s" % (lineno, e))


def _split_key(text):
    """'key: rest' -> (key, rest); None when text is not a mapping entry."""
    if text[0] == "{" or text[0] == "[":
        return None
    q = None
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if q:
            if c == "\\" and q == '"':
                i += 1
            elif c == q:
                q = None
        elif (c == '"' or c == "'") and i == 0:
            q = c
        elif c == ":" and (i + 1 == n or text[i + 1] == " "):
            key = text[:i].rstrip()
            if key and (key[0] == '"' or key[0] == "'"):
                key = _unquote(key)
            return key, text[i + 1:].strip()
        i += 1
    return None


def _is_dash(text):
    return text == "-" or text.startswith("- ")


def _parse_block(lines, i, indent):
    text = lines[i][1]
    if _is_dash(text):
        return _parse_seq(lines, i, indent)
    if _split_key(text) is not None:
        return _parse_map(lines, i, indent)
    return _parse_inline(text, lines[i][2]), i + 1


def _parse_seq(lines, i, indent):
    out = []
    while i < len(lines) and lines[i][0] == indent and _is_dash(lines[i][1]):
        text = lines[i][1]
        rest = text[1:].lstrip(" ")
        lineno = lines[i][2]
        if not rest:
            j = i + 1
            if j < len(lines) and lines[j][0] > indent:
                val, i = _parse_block(lines, j, lines[j][0])
            else:
                val, i = None, j
        else:
            col = indent + (len(text) - len(rest))
            if _is_dash(rest):
                lines[i] = (col, rest, lineno)
                val, i = _parse_seq(lines, i, col)
            elif _split_key(rest) is not None:
                lines[i] = (col, rest, lineno)       # "- key: value" starts a mapping at col
                val, i = _parse_map(lines, i, col)
            else:
                val = _parse_inline(rest, lineno)
                i += 1
        out.append(val)
    return out, i


def _parse_map(lines, i, indent):
    out = {}
    while i < len(lines) and lines[i][0] == indent:
        text = lines[i][1]
        if _is_dash(text):
            break                  # a sequence at the same indent belongs to the parent key
        lineno = lines[i][2]
        kv = _split_key(text)
        if kv is None:
            raise YamlError("line %d: expected 'key: value'" % lineno)
        key, rest = kv
        if key in out:
            raise YamlError("line %d: duplicate key '%s'" % (lineno, key))
        if rest == "":
            j = i + 1
            if j < len(lines) and lines[j][0] > indent:
                val, i = _parse_block(lines, j, lines[j][0])
            elif j < len(lines) and lines[j][0] == indent and _is_dash(lines[j][1]):
                val, i = _parse_seq(lines, j, indent)
            else:
                val, i = None, j
        else:
            val = _parse_inline(rest, lineno)
            i += 1
        out[key] = val
    return out, i


def loads(text):
    lines = _prepare(text)
    if not lines:
        return None
    val, i = _parse_block(lines, 0, lines[0][0])
    if i < len(lines):
        raise YamlError("line %d: unexpected indentation" % lines[i][2])
    return val


def load(path):
    with open(path) as f:
        return loads(f.read())
