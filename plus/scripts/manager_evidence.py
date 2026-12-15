"""Persist each native capture before assertions; replay frozen outer argv once."""
import base64
import hashlib
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

import exact_routes
import hook
import package_routes


class Evidence:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.data = {"method": "Each native command captured once and persisted before assertions; frozen outer argv replayed once",
                     "versions": {}, "cases": [], "scope": "Temporary local fixtures; repeated names favor savings; no universal or billed rate"}
        try:
            import tiktoken
            self.tokenizer = tiktoken.get_encoding("o200k_base")
        except ImportError:
            self.tokenizer = None
        self.data["encoding"] = "o200k_base" if self.tokenizer else None
        self.save()

    def save(self):
        (self.directory / "results.json").write_text(json.dumps(self.data, indent=2) + "\n")

    def capture(self, name, args, cwd, env, expected=0, markers=(), native=False, counter=None, counter_expected="x"):
        args = list(map(str, args))
        result = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=120)
        row = {"case": name, "command": args, "cwd": str(cwd), "exit": result.returncode,
               "env_overrides": {key: env[key] for key in ["NO_COLOR", "CI", "RTK_MANAGER_ENV", "RTK_MANAGER_FAIL",
                   "YARN_GLOBAL_FOLDER", "YARN_ENABLE_NETWORK", "POETRY_CONFIG_DIR", "POETRY_CACHE_DIR",
                   "POETRY_DATA_DIR", "POETRY_VIRTUALENVS_IN_PROJECT"] if key in env},
               "native_route": native, "streams": {stream: {
                   "native": getattr(result, stream).decode("utf-8", "replace"),
                   "native_b64": base64.b64encode(getattr(result, stream)).decode(),
                   "native_sha256": hashlib.sha256(getattr(result, stream)).hexdigest()}
                   for stream in ["stdout", "stderr"]}}
        if counter:
            row["actual_counter"] = Path(counter).read_text() if Path(counter).exists() else None
        self.data["cases"].append(row)
        self.save()  # A failed expectation must never require rerunning a real job for its output.
        assert result.returncode == expected, (name, result)
        for marker in markers:
            assert marker.encode() in result.stdout + result.stderr, (name, marker, result)
        if counter:
            assert row["actual_counter"] == counter_expected, (name, "actual execution count", row["actual_counter"])
        self.replay(row, env)
        return row

    def replay(self, row, env=None):
        args = row["command"]
        command = shlex.join(args)
        rewritten = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash", "permission_mode": "default",
                                  "tool_input": {"command": command}})
        updated = rewritten.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command")
        row["hook_command"] = updated
        self.save()
        assert bool(updated) != row["native_route"], (row["case"], "hook routing", updated)
        folder = self.directory / "replay" / str(len(self.data["cases"]))
        folder.mkdir(parents=True, exist_ok=True)
        shim, counter = folder / Path(args[0]).name, folder / "runs"
        counter.write_text("")
        raw = {stream: base64.b64decode(row["streams"][stream]["native_b64"]) for stream in ["stdout", "stderr"]}
        shim.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport os,sys\n"
                        f"assert sys.argv[1:]=={args[1:]!r}\n"
                        f"p=Path({str(counter)!r});p.write_text(p.read_text()+'x')\n"
                        f"os.write(1,{raw['stdout']!r});os.write(2,{raw['stderr']!r})\n"
                        f"raise SystemExit({row['exit']})\n")
        shim.chmod(0o755)
        argv = shlex.split(updated) if updated else args.copy()
        offset = 2 if updated else 0
        assert argv[offset:] == args, (row["case"], "outer argv changed", argv)
        argv[offset] = str(shim.resolve())  # Replace absolute executables too; PATH-only would rerun real jobs.
        assert package_routes.eligible(argv[offset:]) == package_routes.eligible(args), (row["case"], "replay eligibility changed")
        filtered = subprocess.run(argv, cwd=row["cwd"], env=env or os.environ, capture_output=True, timeout=30)
        row["replay_count"] = len(counter.read_text())
        row["outer_argv_exact"] = True
        row["filtered_exit"] = filtered.returncode
        for stream in ["stdout", "stderr"]:
            packed = getattr(filtered, stream)
            row["streams"][stream].update(filtered=packed.decode("utf-8", "replace"),
                filtered_b64=base64.b64encode(packed).decode(), filtered_sha256=hashlib.sha256(packed).hexdigest())
        self.save()
        assert row["replay_count"] == 1, row["case"]
        assert filtered.returncode == row["exit"], (row["case"], filtered)
        for stream in ["stdout", "stderr"]:
            packed = getattr(filtered, stream)
            expected = raw[stream] if row["native_route"] else package_routes.compact(raw[stream])
            assert packed == expected, (row["case"], stream, "selected codec was not applied")
            assert (packed if row["native_route"] else package_routes.expand(packed)) == raw[stream], (row["case"], stream)
            assert (packed if row["native_route"] else exact_routes.expand(packed)) == raw[stream], (row["case"], stream)
        row["exact_stdout"] = row["exact_stderr"] = True
        if self.tokenizer:
            native = sum(len(self.tokenizer.encode(x.decode(), disallowed_special=())) for x in raw.values())
            packed = sum(len(self.tokenizer.encode(x.decode(), disallowed_special=())) for x in [filtered.stdout, filtered.stderr])
            row["tokens"] = {"native": native, "filtered": packed, "percent": round(100*(1-packed/native), 2) if native else 0}
        self.save()
        print(f"PASS: {row['case']}: exact streams/status/outer argv, replay once; {row.get('tokens')}", flush=True)
