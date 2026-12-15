"""Finite Cargo/Go human builds; exact diagnostic-prefix sharing only."""
from pathlib import Path
import re

import prefix_output

PATTERNS = {
    "rust": re.compile(r"((?:\s*(?:-->|:::) )?[^\n]+?\.rs:)(\d+(?::\d+)?(?:[: ].*|))"),
    "go": re.compile(r"((?:[^\n]+?\.go:(?=\d+(?::\d+)?: ))|"
                     r"(?:(?:=== (?:RUN|PAUSE|CONT)   |\s*--- (?:PASS|FAIL|SKIP): )[^\s/]+/))(.*)"),
}


def kind(args):
    if len(args) < 2:
        return None
    name = Path(args[0]).name
    if name == "cargo" and args[1] in {"build", "check", "clippy"}:
        return "rust"
    if name == "go" and args[1] in {"build", "test", "vet"}:
        return "go"
    return None


def eligible(args):
    family = kind(args)
    if family is None:
        return False
    if family == "rust":
        flags = {"--offline", "--locked", "--frozen", "--release", "--lib", "--bins",
                 "--examples", "--tests", "--benches", "--all-targets", "--all-features",
                 "--no-default-features", "--workspace", "-q", "--quiet", "-v", "--verbose"}
        values = {"-p", "--package", "--features", "-F", "--target", "--target-dir",
                  "--manifest-path", "--jobs", "-j", "--profile", "--bin", "--example",
                  "--test", "--bench", "--exclude", "--color"}
    else:
        flags = {"-race", "-trimpath", "-a"}
        values = {"-p", "-tags", "-mod"}
        if args[1] == "build":
            values |= {"-o"}
        elif args[1] == "test":
            flags |= {"-v", "-short", "-failfast"}
            values |= {"-run", "-skip", "-count", "-timeout", "-parallel", "-shuffle"}
    index = 2
    while index < len(args):
        arg = args[index]
        option, separator, value = arg.partition("=")
        if arg in flags:
            pass
        elif option in values:
            if not separator:
                index += 1
                if index >= len(args):
                    return False
                value = args[index]
            if not value or value.startswith(("-", "@")):
                return False
            if option == "--color" and value != "never":
                return False
        elif family == "go" and not arg.startswith(("-", "@")) and "=" not in arg:
            pass  # Package/file selectors are passed literally to Go.
        else:
            return False
        index += 1
    return True


def compact(raw, family):
    return prefix_output.compact(raw, family, PATTERNS[family])


def expand(raw, family):
    return prefix_output.expand(raw, family)
