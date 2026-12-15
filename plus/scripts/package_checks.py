"""Real local package fixtures executed once; frozen exact adapter replay.

Usage: python3 package_checks.py [EVIDENCE_DIRECTORY]
No user projects, package indexes, global installs or repeated mutations.
"""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipfile

import hook
import package_routes
import python_routes


def check_packages(evidence=None):
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    rows, versions = [], {}
    with tempfile.TemporaryDirectory(prefix="rtk-package-check-") as directory:
        root = Path(directory)
        env = {**os.environ, "RTK_DISABLED": "1", "NO_COLOR": "1", "CI": "1",
               "npm_config_audit": "false", "npm_config_fund": "false",
               "npm_config_update_notifier": "false", "npm_config_cache": str(root / "npm-cache"),
               "UV_OFFLINE": "1", "UV_CACHE_DIR": str(root / "uv-cache"),
               "PIP_NO_INDEX": "1", "PIP_DISABLE_PIP_VERSION_CHECK": "1",
               "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        env.pop("FORCE_COLOR", None)

        def put(path, text):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

        def run(name, args, cwd, expected, markers=(), native=False):
            original = subprocess.run(args, cwd=cwd, env=env, capture_output=True, timeout=90)
            assert original.returncode == expected, (name, original)
            for marker in markers:
                assert marker.encode() in original.stdout + original.stderr, (name, marker, original)
            command = shlex.join(args)
            rewritten = hook.process({"hook_event_name": "PreToolUse", "tool_name": "Bash",
                                      "permission_mode": "default", "tool_input": {"command": command}})
            updated = rewritten.get("hookSpecificOutput", {}).get("updatedInput", {}).get("command")
            assert bool(updated) != native, (name, "hook routing", updated)
            replay = root / "replay"
            replay.mkdir(exist_ok=True)
            shim, counter = replay / Path(args[0]).name, replay / "runs"
            counter.write_text("")
            shim.write_text(f"#!{sys.executable}\nfrom pathlib import Path\nimport os\n"
                            f"p=Path({str(counter)!r}); p.write_text(p.read_text()+'x')\n"
                            f"assert __import__('sys').argv[1:] == {args[1:]!r}\n"
                            f"os.write(1,{original.stdout!r}); os.write(2,{original.stderr!r})\n"
                            f"raise SystemExit({original.returncode})\n")
            shim.chmod(0o755)
            argv = shlex.split(updated) if updated else args.copy()
            offset = 2 if updated else 0
            assert argv[offset:] == args, (name, "outer argv changed", argv)
            argv[offset] = str(shim)
            filtered = subprocess.run(argv, cwd=cwd, env=env, capture_output=True, timeout=30)
            assert counter.read_text() == "x", (name, "execution count")
            assert filtered.returncode == expected, (name, filtered)
            streams = {}
            for stream in ["stdout", "stderr"]:
                raw, packed = getattr(original, stream), getattr(filtered, stream)
                restored = packed if native else package_routes.expand(packed)
                assert restored == raw, (name, stream, packed)
                streams[stream] = {"native": raw.decode(), "filtered": packed.decode(),
                                   "native_bytes": len(raw), "filtered_bytes": len(packed)}
            counts = ([sum(len(tokenizer.encode(x.decode(), disallowed_special=()))
                           for x in [result.stdout, result.stderr]) for result in [original, filtered]]
                      if tokenizer else None)
            tokens = ({"native": counts[0], "filtered": counts[1],
                       "percent": round(100 * (1 - counts[1] / counts[0]), 2) if counts[0] else 0}
                      if counts else None)
            rows.append(dict(case=name, command=args, cwd=str(cwd), exit=expected,
                             native_route=native, outer_argv_exact=True, execution_count=1,
                             exact_stdout=True, exact_stderr=True, tokens=tokens, streams=streams))
            print(f"PASS: {name}: exact streams, exit {expected}; {tokens}", flush=True)

        for tool in ["npm", "pnpm", "uv", "pip", "ruff", "tsc", "pytest"]:
            if shutil.which(tool):
                result = subprocess.run([tool, "--version"], capture_output=True, env=env, timeout=15)
                versions[tool] = (result.stdout + result.stderr).decode()

        local = root / "local"
        put(local / "package.json", json.dumps({"name": "rtk-local-fixture", "version": "1.0.0",
            "scripts": {"postinstall": "node postinstall.js"}}))
        put(local / "postinstall.js", "console.log('LIFECYCLE_OUT');console.error('LIFECYCLE_WARNING');\n")
        for manager in ["npm", "pnpm"]:
            if not shutil.which(manager):
                continue
            project = root / manager
            scripts = {name: "node script.js" for name in ["build", "test", "lint", "typecheck"]}
            package = {"name": "rtk-wrapper-fixture", "version": "1.0.0", "private": True,
                       "scripts": scripts, "dependencies": {"rtk-local-fixture": "file:../local"}}
            put(project / "package.json", json.dumps(package))
            put(project / "script.js", "const fs=require('fs');fs.appendFileSync('actual-runs','x');"
                "console.log('PASS identity_one');console.log('SKIP identity_two reason=fixture');"
                "console.log('ENV '+process.env.RTK_PACKAGE_ENV+' ARG '+process.argv.slice(2));"
                "console.error('WRAPPER_WARNING');\n")
            env["RTK_PACKAGE_ENV"] = "PRESERVED"
            flags = (["--offline", "--no-audit", "--no-fund", "--foreground-scripts"] if manager == "npm"
                     else ["--offline", "--store-dir", str(root / "store"), "--reporter=append-only"])
            run(manager + "-install-lifecycle", [manager, "install", *flags], project,
                0 if manager == "npm" else 1,
                ["LIFECYCLE_WARNING"] if manager == "npm" else ["ERR_PNPM_IGNORED_BUILDS"])
            if manager == "npm":
                run("npm-ci-lifecycle", [manager, "ci", *flags], project, 0, ["LIFECYCLE_WARNING"])
                run("npm-missing-local", [manager, "install", *flags, "file:../missing"], project, 254, ["ENOENT"])
            else:
                package.pop("dependencies")
                put(project / "package.json", json.dumps(package))
                run("pnpm-outdated-lockfile-failure", [manager, "install", *flags], project, 1,
                    ["ERR_PNPM_OUTDATED_LOCKFILE"])
                source = (project / "script.js").read_text()
                project = root / "pnpm-scripts"
                put(project / "package.json", json.dumps(package))
                put(project / "script.js", source)
                run("pnpm-install-no-dependencies", [manager, "install", *flags], project, 0)
            for script in ["build", "test", "lint", "typecheck"]:
                counter = project / "actual-runs"
                counter.write_text("")
                run(manager + "-" + script, [manager, "run", script, "--", "WRAPPER_ARG_MARKER"], project,
                    0, ["WRAPPER_WARNING", "SKIP identity_two reason=fixture", "ENV PRESERVED"])
                assert counter.read_text() == "x", (manager, script, "actual script executed more than once")
            for script in (["test"] if manager == "npm" else ["build", "test", "lint", "typecheck"]):
                counter = project / "actual-runs"
                counter.write_text("")
                run(manager + "-shorthand-" + script, [manager, script], project, 0,
                    ["WRAPPER_WARNING", "SKIP identity_two reason=fixture"])
                assert counter.read_text() == "x", (manager, script, "shorthand script count")
            put(project / "script.js", "console.log('CHILD_FAILURE_OUT');console.error('CHILD_FAILURE_ERR');process.exit(23);\n")
            run(manager + "-build-child-failure", [manager, "run", "build"], project, 23,
                ["CHILD_FAILURE_OUT", "CHILD_FAILURE_ERR"])
            if shutil.which("tsc"):
                filename = "very_long_shared_source_directory/diagnostics_with_repeated_long_filename.ts"
                put(project / filename, "\n".join(f'const bad_{i}: number = "message_{i}";' for i in range(40)) + "\n")
                package["scripts"]["typecheck"] = shlex.join([shutil.which("tsc"), "--noEmit", "--pretty", "false", "--ignoreConfig", filename])
                put(project / "package.json", json.dumps(package))
                tsc_exit = 1 if "Version 7." in versions["tsc"] else 2
                run(manager + "-typecheck-tsc-errors", [manager, "run", "typecheck"], project, tsc_exit, ["error TS2322"])
                if manager == "pnpm":
                    run("pnpm-exec-tsc-errors", [manager, "exec", shutil.which("tsc"), "--noEmit", "--pretty", "false", "--ignoreConfig", filename], project, tsc_exit, ["error TS2322"])

        project = root / "python"
        put(project / "pyproject.toml", '[project]\nname="rtk-python-fixture"\nversion="0.0.0"\nrequires-python=">=3.10"\n')
        put(project / "test_fixture.py", "import os, warnings\nimport pytest\n"
            "def test_pass():\n warnings.warn('PYTEST_WARNING'); assert True\n"
            "@pytest.mark.skip(reason='PYTEST_SKIP_REASON')\ndef test_skip(): pass\n"
            "def test_failure():\n assert os.getenv('RTK_PACKAGE_FAIL') != '1', 'PYTEST_FAILURE'\n")
        filename = "very_long_shared_source_directory/diagnostics_with_repeated_long_filename.py"
        put(project / filename, "\n".join(f'import os as unused_{i}' for i in range(40)) + "\n")
        ruff = ["ruff", "check", "--no-fix", "--output-format", "concise", filename]
        if shutil.which("ruff"):
            run("ruff-concise-errors", ruff, project, 1, [filename + ":40:14: F401"])
            run("ruff-json-native", ["ruff", "check", "--output-format", "json", filename], project, 1, ['"code": "F401"'], native=True)
            put(project / "good.py", "VALUE = 1\n")
            run("ruff-check-success", ["ruff", "check", "good.py"], project, 0, ["All checks passed"])
            run("ruff-format-check-success", ["ruff", "format", "--check", "good.py"], project, 0, ["already formatted"])
            put(project / "bad.py", "def broken(:\n pass\n")
            run("ruff-format-syntax-failure", ["ruff", "format", "--check", "bad.py"], project, 2, ["invalid-syntax", "def broken(:"])
        if shutil.which("uv"):
            run("uv-sync-offline", ["uv", "sync", "--offline", "--no-install-project", "--no-install-workspace"], project, 0)
            prefix = ["uv", "run", "--offline", "--no-project", "--python", shutil.which("python3")]
            if shutil.which("ruff"):
                run("uv-run-ruff-concise-errors", [*prefix, *ruff], project, 1, [filename + ":40:14: F401"])
            if shutil.which("pytest"):
                argv = [*prefix, "pytest", "test_fixture.py", "-q", "-rs", "-W", "default"]
                run("uv-run-pytest-warning-skip", argv, project, 0, ["PYTEST_WARNING", "PYTEST_SKIP_REASON"])
                env["RTK_PACKAGE_FAIL"] = "1"
                run("uv-run-pytest-failure", argv, project, 1, ["PYTEST_FAILURE", "PYTEST_SKIP_REASON"])
                env.pop("RTK_PACKAGE_FAIL")
        wheel = root / "rtk_local_fixture-0.0.0-py3-none-any.whl"
        dist = "rtk_local_fixture-0.0.0.dist-info/"
        with zipfile.ZipFile(wheel, "w") as archive:
            for name, text in {"rtk_local_fixture.py": "VALUE=1\n", dist + "METADATA": "Metadata-Version: 2.1\nName: rtk-local-fixture\nVersion: 0.0.0\n",
                               dist + "WHEEL": "Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n", dist + "RECORD": ""}.items():
                archive.writestr(name, text)
        if shutil.which("pip"):
            run("pip-install-local-wheel", ["pip", "install", "--no-index", "--no-deps", "--target", str(root / "pip-target"), str(wheel)], project, 0, ["Successfully installed"])
            run("pip-missing-local", ["pip", "install", "--no-index", "--no-deps", str(root / "missing")], project, 1, ["ERROR"])
        if shutil.which("uv"):
            run("uv-pip-install-local-wheel", ["uv", "pip", "install", "--offline", "--no-deps", "--target", str(root / "uv-target"), str(wheel)], project, 0, ["Installed"])
    if evidence:
        destination = Path(evidence)
        destination.mkdir(parents=True, exist_ok=True)
        data = dict(method="Each actual outer command executed once; frozen streams replayed through hook-selected exact adapter once",
                    versions=versions, encoding="o200k_base" if tokenizer else None, cases=rows,
                    scope="Local/offline temporary projects; repeated long paths favor savings; no universal or billed rate",
                    adapter_sha256={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                    for name in ["package_routes.py", "package_args.py", "python_routes.py", "prefix_output.py", "exact_routes.py", "hook.py"]})
        (destination / "results.json").write_text(json.dumps(data, indent=2) + "\n")
    return rows


if __name__ == "__main__":
    check_packages(sys.argv[1] if len(sys.argv) > 1 else None)
