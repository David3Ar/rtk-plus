"""Fixtures for routes.py, one or more per route family.

Paths are deliberately deep: the legacy routes share repeated prefixes, so
short paths would never be worth encoding. Families match the port units.
"""
import os
import shlex
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import tea_mock

DEEP = "workspace/packages/core-engine/src/modules/diagnostics"
ROOT_DIR = Path("/tmp/rtk-plus-routes")  # same as routes.ROOT


@dataclass
class Case:
    name: str
    family: str
    argv: list
    setup: callable
    markers: list
    tools: list = field(default_factory=list)
    cwd: str = "."
    unordered: bool = False
    # Test runs follow the test-run rule (plus/docs/rules.md): a summary that keeps
    # every marker is the goal, so "kept" is enough even against a lossless reference.
    summary: bool = False
    # Settings only this case's commands get (a tool's config home, a time zone).
    env: dict = field(default_factory=dict)
    # Filters that drop only layout (padding, margins, box drawing, terminal link
    # escapes): "exact" when native and output hold the same characters in the
    # same order once those are removed.
    layout: bool = False
    # argv is ["sh", "-c", PIPELINE]: the hook rewrites the pipeline as a whole,
    # and the markers are checked in what its last stage prints.
    pipe: bool = False

    def __post_init__(self):
        self.tools = self.tools or [self.argv[0]]


def files(root, mapping):
    for rel, text in mapping.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)


def sh(root, env, *argv):
    subprocess.run(argv, cwd=root, env=env, check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=600)


def node_modules(root, env):
    os.symlink(Path(env["TOOLBOX"]) / "node/node_modules", root / "node_modules")


# --- git / rg ---------------------------------------------------------------

def git_repo(root, env):
    sh(root, env, "git", "init", "-q", "-b", "main")
    sh(root, env, "git", "config", "user.email", "fixture@example.com")
    sh(root, env, "git", "config", "user.name", "Fixture")
    files(root, {f"{DEEP}/widgets/widget_{i}.py": f"value = {i}\n" for i in range(12)})
    sh(root, env, "git", "add", ".")
    sh(root, env, "git", "commit", "-qm", "init")
    files(root, {f"{DEEP}/widgets/widget_{i}.py": f"value = {i} + 1\n" for i in range(12)})
    files(root, {f"{DEEP}/widgets/handler_{i}.py": "pass\n" for i in range(10)})


def rg_tree(root, env):
    files(root, {f"{DEEP}/parsers/parser_{i}.py":
                 "".join(f"# TODO parser {i} step {j}\nx = {j}\n" for j in range(3))
                 for i in range(8)})


# --- C/C++ ------------------------------------------------------------------

WARN_CPP = "".join(f"void warning_{i}() {{ int unused_{i}; }}\n" for i in range(30))
ERROR_CPP = "".join(f"void error_{i}() {{ MISSING_{i}(); }}\n" for i in range(8))


def cpp_sources(root, env):
    files(root, {f"{DEEP}/native/compiler_warnings.cpp": WARN_CPP,
                 f"{DEEP}/native/compiler_errors.cpp": ERROR_CPP,
                 "link/main.cpp": "void CPP_LINK_MARKER();\nint main(){CPP_LINK_MARKER();}\n"})


def make_project(root, env):
    cpp_sources(root, env)
    files(root, {"Makefile": f"all:\n\tc++ -Wall -fsyntax-only {DEEP}/native/compiler_warnings.cpp\n"})


def ninja_project(root, env):
    cpp_sources(root, env)
    files(root, {"build.ninja": "rule cxx\n  command = c++ -Wall -fsyntax-only $in && touch $out\n"
                                f"build stamp: cxx {DEEP}/native/compiler_warnings.cpp\n"})


def cmake_build(root, env):
    cpp_sources(root, env)
    files(root, {f"{DEEP}/native/main.cpp": "int main(){return 0;}\n",
                 "CMakeLists.txt": "cmake_minimum_required(VERSION 3.16)\nproject(fixture CXX)\n"
                 f"add_compile_options(-Wall)\nadd_library(warn OBJECT {DEEP}/native/compiler_warnings.cpp)\n"})
    sh(root, env, "cmake", "-S", ".", "-B", "build", "-G", "Ninja")


def ctest_project(root, env):
    tests = "".join(f"add_test(NAME integration_suite_component_case_{i:02} COMMAND true)\n"
                    for i in range(40))
    files(root, {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.16)\nproject(fixture NONE)\n"
                                   f"enable_testing()\n{tests}"})
    sh(root, env, "cmake", "-S", ".", "-B", "build", "-G", "Ninja")


def ctest_failures(root, env):
    tests = "".join(f"add_test(NAME integration_suite_component_case_{i:02} COMMAND true)\n"
                    for i in range(38))
    tests += ('add_test(NAME broken_alpha COMMAND sh -c "echo CTEST_FAIL_MARKER alpha expected 3 got 4; exit 1")\n'
              'add_test(NAME broken_beta COMMAND sh -c "echo CTEST_FAIL_MARKER beta; exit 2")\n')
    files(root, {"CMakeLists.txt": "cmake_minimum_required(VERSION 3.16)\nproject(fixture NONE)\n"
                                   f"enable_testing()\n{tests}"})
    sh(root, env, "cmake", "-S", ".", "-B", "build", "-G", "Ninja")


# --- Java -------------------------------------------------------------------

JAVA = "package com.example.deep.module;\npublic class App {\n" + "".join(
    f"  void m{i}() {{ MissingType{i} x = null; }}\n" for i in range(6)) + "}\n"
JAVA_PATH = "src/main/java/com/example/deep/module/App.java"
POM = """<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>
<groupId>com.example</groupId><artifactId>fixture</artifactId><version>1.0</version>
<properties><maven.compiler.release>17</maven.compiler.release>
<project.build.sourceEncoding>UTF-8</project.build.sourceEncoding></properties></project>
"""


def maven_project(root, env):
    files(root, {"pom.xml": POM, JAVA_PATH: JAVA})


def gradle_project(root, env):
    files(root, {"settings.gradle": "rootProject.name='fixture'\n",
                 "build.gradle": "plugins { id 'java' }\n", JAVA_PATH: JAVA})


JUNIT_JARS = ["opentest4j-1.3.0", "apiguardian-api-1.1.2", "junit-jupiter-api-5.12.2",
              "junit-jupiter-engine-5.12.2", "junit-platform-engine-1.12.2",
              "junit-platform-commons-1.12.2", "junit-platform-launcher-1.12.2"]
JUNIT_TEST = "src/test/java/com/example/deep/module"


def gradle_test_project(root, env, failing=True):
    """JUnit 5 suites. The jars come from ~/.gradle as files, so `--offline` builds
    against the harness's empty GRADLE_USER_HOME."""
    cache = Path.home() / ".gradle/caches/modules-2/files-2.1"
    (root / "libs").mkdir(parents=True)
    for jar in JUNIT_JARS:
        found = sorted(cache.glob(f"*/*/*/*/{jar}.jar"))
        if not found:
            raise SystemExit(f"gradle test fixture: {jar}.jar not in {cache}")
        shutil.copy(found[0], root / "libs" / f"{jar}.jar")
    tests = {f"{JUNIT_TEST}/Suite{k}Test.java":
             "package com.example.deep.module;\nimport org.junit.jupiter.api.Test;\n"
             "import static org.junit.jupiter.api.Assertions.*;\n"
             f"class Suite{k}Test {{\n" + "".join(
                 f"  @Test void case{i}() {{ assertEquals({i}, {i}); }}\n" for i in range(8)) + "}\n"
             for k in range(3)}
    if failing:
        tests[f"{JUNIT_TEST}/BrokenTest.java"] = (
            "package com.example.deep.module;\nimport org.junit.jupiter.api.Test;\n"
            "import static org.junit.jupiter.api.Assertions.*;\nclass BrokenTest {\n"
            '  @Test void totals() { assertEquals(42, 41, "GRADLE_FAIL_MARKER totals"); }\n'
            '  @Test void names() { assertTrue(false, "GRADLE_FAIL_MARKER names"); }\n'
            "  @Test void fine() { }\n}\n")
    files(root, {"settings.gradle": "rootProject.name='fixture'\n",
                 "build.gradle": "plugins { id 'java' }\n"
                                 "dependencies { testImplementation fileTree('libs') { include '*.jar' } }\n"
                                 "test { useJUnitPlatform() }\n", **tests})


def gradle_test_green(root, env):
    gradle_test_project(root, env, failing=False)


# --- JavaScript / TypeScript ------------------------------------------------

TS = "".join(f"const value_{i}: number = 'text_{i}';\n" for i in range(10))


def ts_project(root, env):
    node_modules(root, env)
    files(root, {f"{DEEP}/types/alpha.ts": TS, f"{DEEP}/types/beta.ts": TS})


def vite_project(root, env):
    node_modules(root, env)
    imports = "".join(f"import('./pages/page_{i}.js');\n" for i in range(20))
    files(root, {"index.html": '<script type="module" src="/src/main.js"></script>\n',
                 "src/main.js": imports,
                 **{f"src/pages/page_{i}.js": f"export const page_{i} = 'page {i}';\n" for i in range(20)}})


def vitest_project(root, env):
    node_modules(root, env)
    body = "import { test, expect } from 'vitest';\n" + "".join(
        f"test('case {i}', () => expect({i}).toBe({i}));\n" for i in range(5))
    files(root, {f"tests/unit/{DEEP}/suite_{i}.test.js": body for i in range(4)})
    files(root, {f"tests/unit/{DEEP}/broken.test.js":
                 "import { test, expect } from 'vitest';\n"
                 "test('VITEST_FAIL_MARKER', () => expect(1).toBe(2));\n"})


def vitest_green_project(root, env):
    vitest_project(root, env)
    (root / f"tests/unit/{DEEP}/broken.test.js").unlink()


def deno_project(root, env):
    tests = "".join(f"Deno.test('case {i}', () => {{ if ({i} % 3 === 0) throw new Error('DENO_FAIL_{i}'); }});\n"
                    for i in range(9))
    files(root, {f"{DEEP}/deno/suite_test.ts": tests, f"{DEEP}/deno/main.ts": TS})


# --- Rust / Go / Python -----------------------------------------------------

def cargo_project(root, env):
    body = "".join(f"pub fn f{i}() {{ let unused_{i} = {i}; }}\n" for i in range(15))
    files(root, {"Cargo.toml": '[package]\nname = "fixture"\nversion = "0.1.0"\nedition = "2021"\n',
                 "src/lib.rs": "pub mod deep;\n", "src/deep/mod.rs": "pub mod diagnostics;\n",
                 "src/deep/diagnostics.rs": body})


def cargo_error(root, env):
    cargo_project(root, env)
    files(root, {"src/deep/diagnostics.rs": "".join(
        f"pub fn f{i}() -> u32 {{ \"CARGO_ERR_{i}\" }}\n" for i in range(6))})


def go_project(root, env):
    vet = "package deep\n\nimport \"fmt\"\n\n" + "".join(
        f"func F{i}() {{ fmt.Printf(\"%d\\n\", \"GO_VET_{i}\") }}\n" for i in range(8))
    tests = "package deep\n\nimport \"testing\"\n\nfunc TestTable(t *testing.T) {\n" + "".join(
        f"\tt.Run(\"sub_case_{i}\", func(t *testing.T) {{}})\n" for i in range(10)) + "}\n"
    files(root, {"go.mod": "module example.com/fixture\n\ngo 1.21\n",
                 f"{DEEP}/deep.go": vet, f"{DEEP}/deep_test.go": tests})


def go_test_project(root, env):
    go_project(root, env)
    (root / DEEP / "deep.go").write_text("package deep\n\nfunc Answer() int { return 42 }\n")


def go_test_failures(root, env):
    tests = "package deep\n\nimport \"testing\"\n\nfunc TestTable(t *testing.T) {\n" + "".join(
        f"\tt.Run(\"sub_case_{i}\", func(t *testing.T) {{ t.Errorf(\"GO_FAIL_{i}\") }})\n"
        for i in range(6)) + "".join(
        f"\tt.Run(\"ok_case_{i}\", func(t *testing.T) {{}})\n" for i in range(6)) + "}\n"
    files(root, {"go.mod": "module example.com/fixture\n\ngo 1.21\n",
                 f"{DEEP}/deep.go": "package deep\n", f"{DEEP}/deep_test.go": tests})


def go_build_error(root, env):
    files(root, {"go.mod": "module example.com/fixture\n\ngo 1.21\n",
                 f"{DEEP}/broken.go": "package deep\n\n" + "".join(
                     f"func G{i}() int {{ return GO_UNDEFINED_{i} }}\n" for i in range(8))})


def ruff_project(root, env):
    body = "".join(f"import module_{i}\n" for i in range(12)) + "x = 1;\n"
    files(root, {f"{DEEP}/lint/a.py": body, f"{DEEP}/lint/b.py": body})


# --- package-manager wrappers ----------------------------------------------

def package_json(root, env, scripts):
    files(root, {"package.json": '{"name":"fixture","version":"1.0.0","private":true,"scripts":'
                                 + str(scripts).replace("'", '"') + "}\n"})


def npm_build(root, env):
    ts_project(root, env)
    package_json(root, env, {"build": f"tsc --noEmit --strict {DEEP}/types/alpha.ts {DEEP}/types/beta.ts"})


def npm_test(root, env):
    vitest_project(root, env)
    package_json(root, env, {"test": "vitest run"})


def npm_test_green(root, env):
    vitest_green_project(root, env)
    package_json(root, env, {"test": "vitest run"})


def npm_test_node(root, env):
    body = "const test = require('node:test');\nconst assert = require('node:assert');\n" + "".join(
        f"test('case {i}', () => assert.strictEqual({i}, {i}));\n" for i in range(8))
    files(root, {"test/a.test.js": body + "test('NODE_FAIL_MARKER', () => assert.strictEqual(1, 2));\n"})
    package_json(root, env, {"test": "node --test"})


def lint_script(root, env):
    ruff_project(root, env)
    package_json(root, env, {"lint": "ruff check --no-cache --output-format concise ."})


# --- rewrite gaps (session review 2026-12-23) --------------------------------
# git grep -n: same records as rg -n, so the same markers. pnpm --filter X test:
# as pnpm test. A pathed ruff: as ruff check. unittest: the test-run rule, so the
# counts, and per failure its title, location and message.

def git_grep_repo(root, env):
    rg_tree(root, env)
    sh(root, env, "git", "init", "-q", "-b", "main")
    sh(root, env, "git", "add", ".")


def pnpm_filter_test(root, env):
    # pnpm 12 refuses a filtered run whose node_modules is a symlink
    # (ERR_PNPM_UNSAFE_TASK_RUN_STATE_PATH), so link the toolbox entries one by one.
    npm_test(root, env)
    (root / "node_modules").unlink()
    (root / "node_modules").mkdir()
    for entry in (Path(env["TOOLBOX"]) / "node/node_modules").iterdir():
        os.symlink(entry, root / "node_modules" / entry.name)


UNITTEST_SERVICE = """import json
import logging
import unittest


class ServiceTests(unittest.TestCase):
    pass


def make(i, failing):
    def test(self):
        print(json.dumps({"event": "container.start", "container": f"svc-{i}"}))
        logging.warning("Keeping protected image registry.example/app:1.%d", i)
        if failing and i in (17, 23):
            self.fail(f"UNITTEST_FAIL_MARKER service {i}")
    return test


for i in range(40):
    setattr(ServiceTests, f"test_service_{i:02d}", make(i, FAILING))
"""


def unittest_project(root, env, failing=True):
    files(root, {"tests/__init__.py": "",
                 "tests/test_service.py": UNITTEST_SERVICE.replace("FAILING", str(failing))})


def unittest_green(root, env):
    unittest_project(root, env, failing=False)


TOOLBOX_RUFF = str(Path.home() / ".agents/harness-skills/toolbox/python/.venv/bin/ruff")


TS_ARGS = ["--noEmit", "--strict", f"{DEEP}/types/alpha.ts", f"{DEEP}/types/beta.ts"]
WARN = f"{DEEP}/native/compiler_warnings.cpp"
ERRS = f"{DEEP}/native/compiler_errors.cpp"
M2 = "-Dmaven.repo.local=/tmp/rtk-plus-routes-cache/m2"


# --- find / docker ps (blocklist, filter rule 2026-12-17) -------------------
# find: upstreams Gruppierung (`dir/ a.py b.py`, Präfix `...`, Startpfad relativ) ist
# in Ordnung (User 2026-12-17). Marker: jedes Unterverzeichnis und jeder Dateiname. docker ps: pro Container ID,
# Name, Image, Status-Anfang und jede Port-Bindung samt Host-Adresse.
FIND_FILES = [f"{DEEP}/{sub}/item_{i}.py" for sub in ("alpha", "beta", "gamma") for i in range(12)]
FIND_NOTES = [f"{DEEP}/notes_{i}.txt" for i in range(6)]
FIND_SUBDIRS = ["alpha/", "beta/", "gamma/"]
FIND_NAMES = sorted({rel.rsplit("/", 1)[1] for rel in FIND_FILES}) + FIND_SUBDIRS


def find_tree(root, env):
    files(root, {rel: "x = 1\n" for rel in FIND_FILES})
    files(root, {rel: "note\n" for rel in FIND_NOTES})


FIND_ABS = ROOT_DIR / "find-abs" / "workspace"


def docker_markers(all_states):
    """Prüfmarker für docker ps, je Container (Entscheidung User 2026-12-17):
    - ID: damit adressiert der Agent den Container (`docker logs <id>`)
    - Name: ebenso, und so erkennt er, welcher Dienst es ist
    - erstes Wort des Status (`Up`, `Exited`): läuft er oder nicht
    - jeder veröffentlichte Port eines laufenden Containers als `host:container`:
      was ist nach außen erreichbar. Gestoppte Container dürfen ihre Ports weglassen,
      sie stellen nichts bereit (User 2026-12-17).
    Nicht verlangt: Image-Registry (beim ps nicht nötig), Bind-Adresse, COMMAND, CREATED.
    """
    if not shutil.which("docker"):
        return []
    argv = ["docker", "ps", "--format", "{{.ID}}\t{{.Names}}\t{{.Status}}\t{{.Ports}}"]
    if all_states:
        argv.insert(2, "-a")
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    markers = []
    for line in out.splitlines():
        cid, name, status, ports = (line.split("\t") + [""] * 4)[:4]
        markers += [cid, name, " ".join(status.split()[:1])]
        for entry in (p.strip() for p in ports.split(",") if status.startswith("Up")):
            if "->" in entry:
                host, container = entry.split("->", 1)
                markers.append(f"{host.rsplit(':', 1)[-1]}:{container.removesuffix('/tcp')}")
    return list(dict.fromkeys(m for m in markers if m))

def tea_login(root, env):
    # tea reads its logins from XDG_CONFIG_HOME, which the case points into root.
    tea_mock.config(root / "xdg", tea_mock.serve())


def tea_env(name):
    return {"XDG_CONFIG_HOME": str(ROOT_DIR / name / "xdg"), "TZ": "UTC"}


TEA_REPO = ["--login", "mock", "--repo", "acme/service"]


def tea_pipe(args, *consumers):
    """A tea view piped into CONSUMERS, the way agents type it."""
    return ["sh", "-c", " | ".join([shlex.join(["tea", *args, *TEA_REPO]), *consumers])]


def tea_piped(name, args, consumers, markers):
    return Case(name, "tea", tea_pipe(args, *consumers), tea_login, markers, tools=["tea"],
                env=tea_env(name), layout=True, pipe=True)

CASES = [
    Case("git-status-short", "git", ["git", "status", "--short"], git_repo, ["widget_0.py", "handler_9.py"]),
    Case("rg-n", "rg", ["rg", "-n", "TODO"], rg_tree, ["parser_0.py:1:", "parser 7 step 2"], unordered=True),
    Case("cpp-warnings", "cpp", ["c++", "-Wall", "-fsyntax-only", WARN], cpp_sources, ["unused_0", "unused_29"]),
    Case("cpp-errors", "cpp", ["clang++", "-fsyntax-only", ERRS], cpp_sources, ["MISSING_0", "MISSING_7"]),
    Case("cpp-linker", "cpp", ["c++", "link/main.cpp"], cpp_sources, ["CPP_LINK_MARKER"]),
    Case("make-warnings", "make", ["make"], make_project, ["unused_0", "unused_29"]),
    Case("ninja-warnings", "make", ["ninja"], ninja_project, ["unused_0", "unused_29"]),
    Case("cmake-build", "cmake", ["cmake", "--build", "build"], cmake_build, ["unused_0", "unused_29"],
         tools=["cmake", "ninja"]),
    Case("ctest-pass", "cmake", ["ctest", "--test-dir", "build"], ctest_project,
         ["40/40 passed"], tools=["ctest", "cmake", "ninja"], summary=True),
    Case("ctest-fail", "cmake", ["ctest", "--test-dir", "build", "--output-on-failure"], ctest_failures,
         ["broken_alpha", "CTEST_FAIL_MARKER alpha expected 3 got 4", "broken_beta", "38/40 passed"],
         tools=["ctest", "cmake", "ninja"], summary=True),
    Case("maven-compile-error", "java", ["mvn", "-B", "-ntp", M2, "compile"], maven_project,
         ["MissingType0", "MissingType5", "BUILD FAILURE"]),
    Case("gradle-compile-error", "java", ["gradle", "--no-daemon", "--offline", "--console=plain", "compileJava"],
         gradle_project, ["MissingType0", "MissingType5", "BUILD FAILED"]),
    Case("gradle-test-fail", "java", ["gradle", "--no-daemon", "--offline", "--console=plain", "test"],
         gradle_test_project, ["BrokenTest > totals() FAILED", "GRADLE_FAIL_MARKER totals", "expected: <42>",
                               "BrokenTest.java:5", "GRADLE_FAIL_MARKER names", "BrokenTest.java:6", "25 passed",
                               "2 failed"], summary=True),
    Case("gradle-test-green", "java", ["gradle", "--no-daemon", "--offline", "--console=plain", "test"],
         gradle_test_green, ["24 passed", "BUILD SUCCESSFUL"], summary=True),
    Case("gradle-build-test-fail", "java", ["gradle", "--no-daemon", "--offline", "--console=plain", "build"],
         gradle_test_project, ["BrokenTest > totals() FAILED", "GRADLE_FAIL_MARKER totals", "expected: <42>",
                               "BrokenTest.java:5", "GRADLE_FAIL_MARKER names", "BrokenTest.java:6", "25 passed",
                               "2 failed"], summary=True),
    Case("gradle-build-test-green", "java", ["gradle", "--no-daemon", "--offline", "--console=plain", "build"],
         gradle_test_green, ["24 passed", "BUILD SUCCESSFUL"], summary=True),
    Case("gradle-build-compile-error", "java", ["gradle", "--no-daemon", "--offline", "--console=plain", "build"],
         gradle_project, ["MissingType0", "MissingType5", "BUILD FAILED"]),
    Case("vite-build", "vite", ["vite", "build"], vite_project, ["page_0-", "page_19-"]),
    Case("tsc-errors", "js", ["tsc", *TS_ARGS], ts_project, ["alpha.ts(1,7)", "beta.ts(10,7)", "TS2322"]),
    Case("vitest-run", "js", ["vitest", "run"], vitest_project,
         ["VITEST_FAIL_MARKER", "expected 1 to be 2", "broken.test.js:2:44", "20 passed (21)"], summary=True),
    Case("vitest-green", "js", ["vitest", "run"], vitest_green_project, ["20 passed (20)"], summary=True),
    Case("deno-test", "js", ["deno", "test", "--no-remote"], deno_project, ["DENO_FAIL_0", "DENO_FAIL_6"]),
    Case("deno-check", "js", ["deno", "check", "--no-remote", f"{DEEP}/deno/main.ts"], deno_project,
         ["TS2322", "main.ts"]),
    Case("cargo-check-warnings", "rust-go", ["cargo", "check"], cargo_project, ["unused_0", "unused_14"]),
    Case("cargo-clippy", "rust-go", ["cargo", "clippy"], cargo_project, ["unused_0", "unused_14"]),
    Case("cargo-build-error", "rust-go", ["cargo", "build"], cargo_error, ["CARGO_ERR_0", "CARGO_ERR_5", "E0308"]),
    Case("go-vet", "rust-go", ["go", "vet", "./..."], go_project, ["GO_VET_0", "GO_VET_7"]),
    Case("go-test-v", "rust-go", ["go", "test", "-v", "-count", "1", "./..."], go_test_project,
         ["11 passed"]),
    Case("go-test-v-fail", "rust-go", ["go", "test", "-v", "-count", "1", "./..."], go_test_failures,
         ["GO_FAIL_0", "GO_FAIL_5", "sub_case_5", "deep_test.go:6", "6 passed"]),
    Case("go-test-fail", "rust-go", ["go", "test", "-count", "1", "./..."], go_test_failures,
         ["GO_FAIL_0", "GO_FAIL_5", "sub_case_5"]),
    Case("go-build-error", "rust-go", ["go", "build", "./..."], go_build_error, ["GO_UNDEFINED_0"]),
    Case("ruff-check", "ruff", ["ruff", "check", "--no-cache", "--output-format", "concise", "."], ruff_project,
         ["a.py:1:8", "b.py:12:8", "F401"]),
    Case("ruff-check-full", "ruff", ["ruff", "check", "--no-cache", "."], ruff_project,
         ["a.py:1:8", "b.py:12:8", "F401"]),
    Case("ruff-format-check", "ruff", ["ruff", "format", "--check", "--no-cache", "."], ruff_project,
         ["a.py", "b.py"]),
    Case("npm-run-build", "packages", ["npm", "run", "build"], npm_build, ["alpha.ts(1,7)", "TS2322"]),
    Case("npm-test", "packages", ["npm", "test"], npm_test,
         ["VITEST_FAIL_MARKER", "expected 1 to be 2", "broken.test.js:2:44", "20 passed (21)"], summary=True),
    Case("npm-test-green", "packages", ["npm", "test"], npm_test_green, ["20 passed (20)"], summary=True),
    Case("pnpm-test", "packages", ["pnpm", "test"], npm_test,
         ["VITEST_FAIL_MARKER", "expected 1 to be 2", "broken.test.js:2:44", "20 passed (21)"], summary=True),
    Case("npm-test-node", "packages", ["npm", "test"], npm_test_node,
         ["NODE_FAIL_MARKER", "a.test.js:11", "pass 8", "fail 1"], summary=True),
    Case("pnpm-run-lint", "packages", ["pnpm", "run", "lint"], lint_script, ["a.py:1:8", "F401"]),
    Case("bun-run-build", "packages", ["bun", "run", "build"], npm_build, ["alpha.ts(1,7)", "TS2322"]),
    Case("yarn-run-build", "packages", ["yarn", "run", "build"], npm_build, ["alpha.ts(1,7)"]),
    Case("uv-run-ruff", "packages", ["uv", "run", "--no-project", "ruff", "check", "--no-cache",
                                     "--output-format", "concise", "."], ruff_project, ["a.py:1:8", "F401"]),
    Case("poetry-run-ruff", "packages", ["poetry", "run", "ruff", "check", "."], ruff_project, ["F401"]),
    Case("find-name", "find", ["find", ".", "-name", "*.py"], find_tree, FIND_NAMES, unordered=True),
    Case("find-type-f", "find", ["find", ".", "-type", "f"], find_tree,
         FIND_NAMES + [rel.rsplit("/", 1)[1] for rel in FIND_NOTES], unordered=True),
    Case("find-abs", "find", ["find", str(FIND_ABS), "-name", "*.py"], find_tree, FIND_NAMES, unordered=True),
    Case("docker-ps", "docker", ["docker", "ps"], lambda root, env: None, docker_markers(False)),
    Case("docker-ps-a", "docker", ["docker", "ps", "-a"], lambda root, env: None, docker_markers(True)),
    Case("git-grep-n", "gaps", ["git", "grep", "-n", "TODO"], git_grep_repo,
         ["parser_0.py:1:", "parser 7 step 2"], unordered=True),
    Case("pnpm-filter-test", "gaps", ["pnpm", "--filter", "fixture", "test"], pnpm_filter_test,
         ["VITEST_FAIL_MARKER", "expected 1 to be 2", "broken.test.js:2:44", "20 passed (21)"], summary=True),
    Case("ruff-check-pathed", "gaps", [TOOLBOX_RUFF, "check", "--no-cache", "."], ruff_project,
         ["a.py:1:8", "b.py:12:8", "F401"]),
    Case("unittest-fail", "gaps", ["python3", "-m", "unittest", "discover", "-s", "tests"], unittest_project,
         ["FAIL: test_service_17", "UNITTEST_FAIL_MARKER service 17", "FAIL: test_service_23",
          "UNITTEST_FAIL_MARKER service 23", "test_service.py\", line 15", "Ran 40 tests", "failures=2"],
         summary=True),
    Case("unittest-green", "gaps", ["python3", "-m", "unittest", "discover", "-s", "tests"], unittest_green,
         ["Ran 40 tests", "OK"], summary=True),
    # tea renders issues against tea_mock's made-up repository.
    Case("tea-issues", "tea", ["tea", "issues", *TEA_REPO], tea_login,
         ["INDEX", "TITLE", "LABELS", "fix: retry the export when the storage token expired",
          "feat: show fiscal years and create new ones under /fiscal-years",
          "chore: add a Postman collection for the backend API",
          "test: open the exports on Windows (epic #4)",
          "docs: describe the deployment of the preview stage", "Kind/Bug", "Kind/Feature",
          "Kind/Testing", "Kind/Documentation", "Alex Example"],
         env=tea_env("tea-issues"), layout=True),
    Case("tea-issue-comments", "tea", ["tea", "issues", "7", "--comments", *TEA_REPO], tea_login,
         ["# #7 chore: add health checks for frontend and backend (open)",
          "@alex.example created 2026-11-02 09:15", "## Goal", "has a healthcheck (pg_isready).",
          "### Backend: Spring Boot Actuator",
          '  test: ["CMD", "curl", "-f", "http://localhost:8080/actuator/health"]',
          "  interval: 10s", "• serve a static /healthz from nginx", "Compose healthcheck reference",
          "https://docs.docker.com/reference/compose-file/services/#healthcheck", "## Comments",
          "**@sam.sample** wrote on 2026-11-04 08:00:", "/acme/service/actions/runs/53/jobs/0",
          "**@alex.example** wrote on 2026-11-05 17:30:",
          "Done in #13. Closing once the preview stage shows all services healthy."],
         env=tea_env("tea-issue-comments"), layout=True),
    # tea in a pipe, in the forms of the session review: a stage that shows lines
    # (head, tail) or picks them by number (sed -n 'a,bp') must get the same lines,
    # a stage that reads the text gets native output.
    # head: the header and the first two rows.
    tea_piped("tea-issues-head", ["issues"], ["head -n 5"],
              ["INDEX", "TITLE", "fix: retry the export when the storage token expired",
               "feat: show fiscal years and create new ones under /fiscal-years"]),
    # Lines 6 and 7 are the third and fourth row: a dropped border line shifts them.
    tea_piped("tea-issues-sed", ["issues"], ["sed -n '6,7p'"],
              ["chore: add a Postman collection for the backend API",
               "test: open the exports on Windows (epic #4)"]),
    # Lines 19 to 21 are the code block, with its indentation relative to the text.
    tea_piped("tea-issue-sed", ["issues", "7", "--comments"], ["sed -n '19,21p'"],
              ["healthcheck:", '  test: ["CMD", "curl", "-f", "http://localhost:8080/actuator/health"]',
               "  interval: 10s"]),
    # tail: the last comment, author line included.
    tea_piped("tea-issue-tail", ["issues", "7", "--comments"], ["tail -n 4"],
              ["**@alex.example** wrote on 2026-11-05 17:30:",
               "Done in #13. Closing once the preview stage shows all services healthy."]),
    # grep also reads link targets: the line naming the CI run in its escape only goes
    # natively, so a filtered producer would bring it back.
    tea_piped("tea-issue-grep", ["issues", "7", "--comments"], ["grep -v 'actions/runs'"],
              ["## Comments", "**@sam.sample** wrote on 2026-11-04 08:00:",
               "Done in #13. Closing once the preview stage shows all services healthy."]),
]
