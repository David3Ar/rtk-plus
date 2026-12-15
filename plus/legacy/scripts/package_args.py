"""Strict reviewed install/sync flags; arbitrary package operations stay native."""


def options(args, flags=(), values=(), choices=None, local=False, selectors=False):
    choices = choices or {}
    index = 0
    packages = 0
    while index < len(args):
        arg = args[index]
        key, separator, value = arg.partition("=")
        if arg in flags:
            pass
        elif key in values or key in choices:
            if not separator:
                index += 1
                if index >= len(args):
                    return False
                value = args[index]
            if not value or value.startswith(("-", "@")):
                return False
            if key in choices and value not in choices[key]:
                return False
        elif local and arg.startswith(("./", "../", "/", "file:")):
            packages += 1
        elif local and not arg.startswith(("-", "@")) and arg.endswith(".whl") and ":" not in arg:
            packages += 1
        elif local and arg == ".":
            packages += 1
        elif selectors and arg and not arg.startswith(("-", "@")) and "=" not in arg:
            pass
        else:
            return False
        index += 1
    return packages if local else True


def install(args):
    tool, command = args[:2]
    rest = args[2:]
    if tool == "npm":
        parsed = options(rest, {"--offline", "--no-audit", "--no-fund", "--foreground-scripts"},
                         local=command == "install")
        # install/ci without a positional package are reviewed too.
        return parsed is not False
    if tool == "pnpm":
        return options(rest, {"--offline", "--frozen-lockfile"}, {"--store-dir"},
                       {"--reporter": {"append-only"}, "--ignore-scripts": {"false"}})
    if tool == "yarn":
        return options(rest, {"--offline", "--non-interactive"})
    if tool == "bun":
        return options(rest, {"--offline", "--no-progress"}, {"--cache-dir"})
    flags = {"--no-deps"} | ({"--offline"} if tool == "uv" else {"--no-index"})
    return bool(options(rest, flags, {"--target"}, local=True))


def script_selectors(rest):
    # Yarn versions interpret -- differently; approve it without consuming argv.
    selectors = rest[1:] if rest[:1] == ["--"] else rest
    return all(arg and not arg.startswith(("-", "@")) and "=" not in arg for arg in selectors)
