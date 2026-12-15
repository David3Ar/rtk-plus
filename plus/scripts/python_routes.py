"""Finite Ruff human checks with reversible concise diagnostic locations."""
from pathlib import Path
import re

import prefix_output

KIND = "ruff"
DIAGNOSTIC = re.compile(r"([^\n]+?\.py:)(\d+:\d+: .*)")


def eligible(args):
    if len(args) < 2 or Path(args[0]).name != "ruff" or args[1] not in {"check", "format"}:
        return False
    flags = {"--no-cache"}
    values = {"--exclude", "--extend-exclude", "--target-version"}
    if args[1] == "check":
        flags |= {"--no-fix"}
        values |= {"--select", "--extend-select", "--ignore", "--extend-ignore"}
    else:
        flags |= {"--check"}
        if "--check" not in args[2:]:
            return False
    index = 2
    while index < len(args):
        arg = args[index]
        key, separator, value = arg.partition("=")
        if arg in flags:
            pass
        elif key in values or (args[1] == "check" and key == "--output-format"):
            if not separator:
                index += 1
                if index >= len(args):
                    return False
                value = args[index]
            if not value or value.startswith(("-", "@")):
                return False
            if key == "--output-format" and value != "concise":
                return False
        elif arg.startswith(("-", "@")):
            return False
        index += 1
    return True


def compact(raw):
    return prefix_output.compact(raw, KIND, DIAGNOSTIC)


def expand(raw):
    try:
        return prefix_output.expand(raw, KIND)
    except (ValueError, KeyError, IndexError, UnicodeError):
        return raw
