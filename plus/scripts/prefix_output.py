"""Shared exact prefix dictionary for reviewed plain-text build output."""
from collections import Counter
import json
import re

LITERAL = b"@raw: literal bytes follow\n"
MAGIC = (b"RTK-PREFIX-v1 ", b"RTK-CTEST-v1")


def header(kind):
    return f"RTK-PREFIX-v1 {kind} (expand @N: at line start; other lines unchanged)\n"


def protect(raw, kind):
    """Quote magic-leading native output visibly; decode exactly one layer."""
    # Native output may itself be a complete dictionary, including another kind.
    # Quote one layer so a decoder never mistakes that literal output for ours.
    if raw.startswith(MAGIC):
        return header(kind).encode() + LITERAL + raw
    return raw


def compact(raw, kind, pattern):
    protected = protect(raw, kind)
    if protected != raw:
        return protected
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw
    if not text.endswith("\n") or any(c in text for c in "\r\x00\x1b"):
        return raw
    lines = text.split("\n")[:-1]
    if any(re.match(r"^@\d+[:=]", line) for line in lines):
        return raw
    records = [re.fullmatch(pattern, line) for line in lines]
    assert all(match[1] + match[2] == line for line, match in zip(lines, records) if match)
    counts = Counter(match[1] for match in records if match)
    prefixes = {prefix: index for index, prefix in enumerate(
        prefix for prefix, count in counts.items() if count > 1)}
    if not prefixes:
        return raw
    output = header(kind) + "".join(f"@{i}={json.dumps(prefix, ensure_ascii=False)}\n"
                                    for prefix, i in prefixes.items())
    output += "".join(f"@{prefixes[match[1]]}:{match[2]}\n"
                      if match and match[1] in prefixes else line + "\n"
                      for line, match in zip(lines, records))
    packed = output.encode("utf-8")
    if len(packed) >= len(raw) * .8 or len(raw) - len(packed) < 40:
        return raw
    assert expand(packed, kind) == raw
    return packed


def expand(raw, kind):
    if not raw.startswith(header(kind).encode()):
        return raw
    body = raw[len(header(kind).encode()):]
    if body.startswith(LITERAL):
        literal = body[len(LITERAL):]
        return literal if literal.startswith(MAGIC) else raw
    try:
        text = body.decode("utf-8")
        if not text.endswith("\n") or any(c in text for c in "\r\x00\x1b"):
            return raw
        lines = text.split("\n")[:-1]
        prefixes = {}
        index = 0
        while index < len(lines) and re.match(r"^@\d+=", lines[index]):
            key, value = lines[index].split("=", 1)
            value = json.loads(value)
            if key != f"@{len(prefixes)}" or not isinstance(value, str):
                return raw
            prefixes[key] = value
            index += 1
        if not prefixes or index == len(lines):
            return raw
        output = []
        referenced = set()
        for line in lines[index:]:
            match = re.fullmatch(r"(@\d+):(.*)", line)
            if match:
                output.append(prefixes[match[1]] + match[2])
                referenced.add(match[1])
            elif re.match(r"^@(?:\d+[=:]|raw=)", line):
                return raw
            else:
                output.append(line)
        if referenced != prefixes.keys():
            return raw
        return ("\n".join(output) + "\n").encode("utf-8")
    except (UnicodeDecodeError, ValueError, KeyError):
        return raw
