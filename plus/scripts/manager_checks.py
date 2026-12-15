"""Optional real local Yarn/Bun/Poetry fixtures with immediately saved evidence.

Usage: python3 manager_checks.py [EVIDENCE_DIRECTORY]
Discover tools on PATH, or set RTK_YARN_BIN, RTK_YARN_BERRY_BIN, RTK_BUN_BIN,
RTK_POETRY_BIN. JavaScript Yarn distributions get a temporary `yarn` symlink.
No package downloads or user projects. Install/sync logs may offer no savings.
Yarn: human install (Classic offline/non-interactive; Berry default), four run
scripts with literal arguments and optional --, plus test shorthand only.
Bun: local human install with offline/no-progress/cache-dir, four run scripts.
Direct Bun test/check, reporters, watch and other commands remain native.
Poetry: argument-free install/sync; run finite human pytest/Ruff checks only.
"""
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile

from manager_evidence import Evidence


def check_managers(evidence=None):
    destination = Path(evidence) if evidence else Path(tempfile.mkdtemp(prefix="rtk-manager-evidence-"))
    proof = Evidence(destination)
    with tempfile.TemporaryDirectory(prefix="rtk-manager-fixtures-") as directory:
        root = Path(directory)
        env = {**os.environ, "RTK_DISABLED": "1", "NO_COLOR": "1", "CI": "1", "RTK_MANAGER_ENV": "FORWARDED",
               "YARN_ENABLE_IMMUTABLE_INSTALLS": "false", "YARN_ENABLE_NETWORK": "false",
               "YARN_ENABLE_TELEMETRY": "false", "YARN_ENABLE_SCRIPTS": "true", "YARN_IGNORE_PATH": "1",
               "YARN_GLOBAL_FOLDER": str(root / "yarn-global"),
               "POETRY_CONFIG_DIR": str(root / "poetry-config"), "POETRY_CACHE_DIR": str(root / "poetry-cache"),
               "POETRY_DATA_DIR": str(root / "poetry-data"), "POETRY_VIRTUALENVS_IN_PROJECT": "true",
               "POETRY_NO_INTERACTION": "1", "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"}
        env.pop("FORCE_COLOR", None)
        env.pop("VIRTUAL_ENV", None)

        def put(path, text):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)

        def tool(name, variable, label=None):
            binary = os.environ.get(variable) or shutil.which(name)
            if not binary:
                print(f"SKIP: {name}: set {variable} for an isolated installation")
                return None
            binary = str(Path(binary).absolute())
            if Path(binary).name != name:
                alias = root / "aliases" / (label or name) / name
                alias.parent.mkdir(parents=True, exist_ok=True)
                alias.symlink_to(binary)
                binary = str(alias)
            row = proof.capture((label or name) + "-version", [binary, "--version"], root, env, native=True)
            proof.data["versions"][label or name] = {"executable": binary,
                "target": str(Path(binary).resolve()), "output": row["streams"]["stdout"]["native"] + row["streams"]["stderr"]["native"]}
            proof.save()
            return binary

        yarn = tool("yarn", "RTK_YARN_BIN", "yarn")
        berry = tool("yarn", "RTK_YARN_BERRY_BIN", "yarn-berry") if os.environ.get("RTK_YARN_BERRY_BIN") else None
        bun = tool("bun", "RTK_BUN_BIN")
        poetry = tool("poetry", "RTK_POETRY_BIN")
        node, tsc = shutil.which("node"), shutil.which("tsc")
        tsc_exit = 2
        if tsc and any([yarn, berry, bun]):
            row = proof.capture("tsc-version", [tsc, "--version"], root, env, native=True)
            tsc_exit = 1 if "Version 7." in row["streams"]["stdout"]["native"] else 2
        for label, executable in [("yarn", yarn), ("yarn-berry", berry), ("bun", bun)]:
            if not executable or not node:
                continue
            version = proof.data["versions"][label]["output"].strip()
            project = root / label
            project.mkdir()
            local = root / (label + "-dependency")
            install_counter = root / (label + "-lifecycle-count")
            put(local / "postinstall.cjs", f"const fs=require('fs');fs.appendFileSync({str(install_counter)!r},'x');"
                "console.log('LIFECYCLE_STDOUT');console.error('LIFECYCLE_STDERR');\n")
            put(local / "package.json", json.dumps({"name": "rtk-local-manager", "version": "1.0.0",
                "scripts": {"postinstall": shlex.join([node, "postinstall.cjs"])}}))
            package = {"name": "rtk-manager-fixture", "version": "1.0.0", "private": True,
                       "dependencies": {"rtk-local-manager": "file:../" + local.name},
                       "scripts": {name: shlex.join([node, "script.cjs"]) for name in ["build", "test", "lint", "typecheck"]}}
            if label == "bun":
                package["trustedDependencies"] = ["rtk-local-manager"]
            put(project / "package.json", json.dumps(package))
            if label.startswith("yarn"):
                put(project / ".yarnrc.yml", "nodeLinker: node-modules\nenableScripts: true\nenableGlobalCache: false\n"
                    f"cacheFolder: {json.dumps(str(root / (label + '-cache')))}\n")
            flags = (["--offline", "--non-interactive"] if label.startswith("yarn") and version.startswith("1.") else
                     ["--offline", "--no-progress", "--cache-dir", str(root / "bun-cache")] if label == "bun" else [])
            proof.capture(label + "-install-lifecycle", [executable, "install", *flags], project, env,
                          counter=install_counter)
            if label == "bun":
                untrusted = root / "bun-untrusted"
                untrusted.mkdir()
                package.pop("trustedDependencies")
                put(untrusted / "package.json", json.dumps(package))
                install_counter.unlink()
                proof.capture("bun-install-untrusted-default", [executable, "install"], untrusted, env,
                              counter=install_counter, counter_expected=None)
            counter = project / "actual-runs"
            put(project / "script.cjs", "const fs=require('fs');fs.appendFileSync('actual-runs','x');"
                "console.log('CHILD_ARGV='+JSON.stringify(process.argv.slice(2)));"
                "console.log('CHILD_ENV='+process.env.RTK_MANAGER_ENV);console.log('CHILD_STDOUT');"
                "console.error('CHILD_STDERR');if(process.env.RTK_MANAGER_FAIL==='1')process.exit(23);\n")
            for script in ["build", "test", "lint", "typecheck"]:
                counter.write_text("")
                forwarded = ["--", "ARG_ONE", "ARG_TWO"] if label.startswith("yarn") else ["ARG_ONE", "ARG_TWO"]
                proof.capture(label + "-run-" + script, [executable, "run", script, *forwarded], project, env,
                              markers=["CHILD_ENV=FORWARDED", "ARG_ONE", "CHILD_STDERR"], counter=counter)
            counter.write_text("")
            other = ["ARG_NO_SEPARATOR"] if label.startswith("yarn") else ["--", "ARG_AFTER_SEPARATOR"]
            proof.capture(label + "-run-build-other-separator", [executable, "run", "build", *other], project, env,
                          markers=["CHILD_STDOUT"], counter=counter)
            if label.startswith("yarn"):
                counter.write_text("")
                proof.capture(label + "-test-shorthand", [executable, "test"], project, env, counter=counter)
            counter.write_text("")
            proof.capture(label + "-child-failure", [executable, "run", "build"], project,
                          {**env, "RTK_MANAGER_FAIL": "1"}, expected=23, markers=["CHILD_STDERR"], counter=counter)
            if tsc:
                filename = "long_shared_source_directory/repeated_diagnostic_filename_for_manager_evidence.ts"
                put(project / filename, "\n".join(f'const bad_{i}: number = "VALUE_{i}";' for i in range(25)) + "\n")
                package["scripts"]["typecheck"] = shlex.join([tsc, "--noEmit", "--pretty", "false",
                    *(["--ignoreConfig"] if tsc_exit == 1 else []), filename])
                put(project / "package.json", json.dumps(package))
                row = proof.capture(label + "-typecheck-25-errors", [executable, "run", "typecheck"], project,
                                    env, expected=tsc_exit, markers=["error TS2322"])
                assert row["streams"]["stdout"]["native"].count("error TS2322") == 25
        if poetry:
            project = root / "poetry"
            put(project / "pyproject.toml", '[tool.poetry]\nname="rtk-manager-fixture"\nversion="0.0.0"\n'
                'package-mode=false\n[tool.poetry.dependencies]\npython=">=3.10,<4.0"\n')
            proof.capture("poetry-install-local", [poetry, "install"], project, env)
            proof.capture("poetry-sync-local", [poetry, "sync"], project, env)
            ruff, pytest = shutil.which("ruff"), shutil.which("pytest")
            if ruff:
                filename = "long_shared_python_source_directory/repeated_filename_for_poetry_ruff_evidence.py"
                put(project / filename, "\n".join(f"import os as unused_{i}" for i in range(20)) + "\n")
                row = proof.capture("poetry-ruff-20-errors", [poetry, "run", ruff, "check", "--output-format", "concise", filename],
                                    project, env, expected=1, markers=["F401"])
                assert row["streams"]["stdout"]["native"].count("F401") == 20
                proof.capture("poetry-ruff-json-native", [poetry, "run", ruff, "check", "--output-format", "json", filename],
                              project, env, expected=1, native=True)
            if pytest:
                counter = project / "actual-test-runs"
                put(project / "test_fixture.py", "from pathlib import Path\nimport os,warnings,pytest\n"
                    "p=Path('actual-test-runs');p.write_text(p.read_text()+'x')\n"
                    "def test_env():\n assert os.environ['RTK_MANAGER_ENV']=='FORWARDED'; warnings.warn('POETRY_WARNING')\n"
                    "@pytest.mark.skip(reason='POETRY_SKIP_REASON')\ndef test_skip(): pass\n"
                    "def test_failure():\n assert os.getenv('RTK_MANAGER_FAIL')!='1','POETRY_FAILURE'\n")
                for fail in [False, True]:
                    counter.write_text("")
                    proof.capture("poetry-pytest-" + ("failure" if fail else "pass"),
                        [poetry, "run", pytest, "-v", "-ra", "-W", "default"], project,
                        {**env, "RTK_MANAGER_FAIL": "1" if fail else "0"}, expected=int(fail),
                        markers=["POETRY_WARNING", "POETRY_SKIP_REASON"], counter=counter)
    proof.data["adapter_sha256"] = {name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
        for name in ["package_routes.py", "package_args.py", "prefix_output.py", "exact_routes.py", "hook.py"]}
    proof.save()
    print(f"Evidence: {destination / 'results.json'}")
    return proof.data["cases"]


if __name__ == "__main__":
    check_managers(sys.argv[1] if len(sys.argv) > 1 else None)
