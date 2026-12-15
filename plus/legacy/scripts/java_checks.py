"""Real synthetic Maven/Gradle builds, tests and frozen adapter roundtrips.

Usage: python3 java_checks.py [EVIDENCE_DIRECTORY]
Dependencies are isolated under /tmp/rtk-java-deps; no user project is run.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile

import java_routes


def check_java(evidence=None):
    tools = [tool for tool in ["mvn", "gradle"] if shutil.which(tool)]
    if not tools:
        print("SKIP: Maven/Gradle unavailable")
        return
    if evidence:
        evidence = Path(evidence)
        evidence.mkdir(parents=True, exist_ok=True)
    try:
        import tiktoken
        tokenizer = tiktoken.get_encoding("o200k_base")
    except ImportError:
        tokenizer = None
    dependencies = Path("/tmp/rtk-java-deps")
    dependencies.mkdir(exist_ok=True)
    env = {**os.environ, "NO_COLOR": "1", "RTK_DISABLED": "1", "TERM": "dumb",
           "GRADLE_USER_HOME": str(dependencies / "gradle")}
    java = subprocess.run(["java", "-XshowSettings:properties", "-version"], capture_output=True, env=env)
    home = re.search(r"java.home = (.+)", java.stderr.decode())
    if home:
        env["JAVA_HOME"] = home[1].strip()
    rows = []
    with tempfile.TemporaryDirectory(prefix="rtk-java-build-") as directory:
        root = Path(directory) / "project with spaces/long_source_diagnostic_fixture_directory"
        source = root / "src/main/java/fixture"
        tests = root / "src/test/java/fixture"
        source.mkdir(parents=True)
        tests.mkdir(parents=True)
        valid = 'package fixture; public class App { public static int value(){return 4;} }\n'
        (source / "App.java").write_text(valid)
        (tests / "ImportantRegressionTest.java").write_text(
            'package fixture; import org.junit.jupiter.api.*; public class ImportantRegressionTest {\n'
            + "\n".join(f'@Test void identity_{i:02d}(){{Assertions.assertEquals(4,App.value());}}' for i in range(30))
            + '\n@Test void skipped_identity(){System.out.println("SKIP_REASON_MARKER");'
            'Assumptions.assumeTrue(false,"SKIP_REASON_MARKER");}\n'
            '@Test void failure_identity(){Assertions.assertFalse(Boolean.getBoolean("fixture.fail"),'
            '"ASSERT_FAILURE_MARKER");}\n}\n')
        (root / "pom.xml").write_text(
            '<project xmlns="http://maven.apache.org/POM/4.0.0"><modelVersion>4.0.0</modelVersion>'
            '<groupId>fixture</groupId><artifactId>rtk-java</artifactId><version>1.0</version>'
            '<properties><maven.compiler.release>17</maven.compiler.release>'
            '<project.build.sourceEncoding>UTF-8</project.build.sourceEncoding></properties>'
            '<dependencies><dependency><groupId>org.junit.jupiter</groupId><artifactId>junit-jupiter</artifactId>'
            '<version>5.11.4</version><scope>test</scope></dependency></dependencies>'
            '<build><plugins><plugin><groupId>org.apache.maven.plugins</groupId><artifactId>maven-compiler-plugin</artifactId>'
            '<version>3.13.0</version></plugin><plugin><groupId>org.apache.maven.plugins</groupId>'
            '<artifactId>maven-surefire-plugin</artifactId><version>3.5.2</version>'
            '</plugin></plugins></build></project>\n')
        (root / "settings.gradle").write_text("rootProject.name='rtk-java-fixture'\n")
        (root / "build.gradle").write_text(
            "plugins { id 'java' }\nrepositories { mavenCentral() }\n"
            "dependencies { testImplementation 'org.junit.jupiter:junit-jupiter:5.11.4'; "
            "testRuntimeOnly 'org.junit.platform:junit-platform-launcher:1.11.4' }\n"
            "java { sourceCompatibility = JavaVersion.VERSION_17; targetCompatibility = JavaVersion.VERSION_17 }\n"
            "test { useJUnitPlatform(); systemProperty 'fixture.fail', project.findProperty('failFixture') ?: 'false'; "
            "testLogging { events 'passed','failed','skipped'; exceptionFormat='full'; showStandardStreams=true } }\n")

        def run(name, args, expected, markers):
            original = subprocess.run(args, cwd=root, env=env, capture_output=True, timeout=300)
            assert original.returncode == expected, (name, original)
            for marker in markers:
                assert marker.encode() in original.stdout + original.stderr, (name, marker, original)
            # Only replay this synthetic fixture's frozen streams through the selected adapter.
            with tempfile.TemporaryDirectory(dir=root) as temporary:
                shim = Path(temporary) / Path(args[0]).name
                shim.write_text(f"#!{sys.executable}\nimport os\n"
                                f"os.write(1,{original.stdout!r}); os.write(2,{original.stderr!r})\n"
                                f"raise SystemExit({original.returncode})\n")
                shim.chmod(0o755)
                import hook
                command = shlex.join(args)
                payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "permission_mode": "default",
                           "tool_input": {"command": command}}
                updated = hook.process(payload).get("hookSpecificOutput", {}).get("updatedInput", {}).get("command")
                assert updated, (name, "Java hook route not integrated")
                argv = shlex.split(updated)
                assert argv[2:] == args, (name, argv)
                argv[2] = str(shim)  # Absolute original paths must not execute the real build twice.
                filtered = subprocess.run(argv, cwd=root, env=env, capture_output=True, timeout=30)
            assert filtered.returncode == original.returncode, name
            streams = {}
            for stream in ["stdout", "stderr"]:
                raw, packed = getattr(original, stream), getattr(filtered, stream)
                assert java_routes.expand(packed, java_routes.kind(args)) == raw, (name, stream)
                streams[stream] = dict(native=raw.decode(), filtered=packed.decode())
            counts = [sum(len(tokenizer.encode(s.decode(), disallowed_special=()))
                          for s in [p.stdout, p.stderr]) for p in [original, filtered]] if tokenizer else None
            tokens = dict(native=counts[0], filtered=counts[1],
                          percent=round(100*(1-counts[1]/counts[0]),2) if counts[0] else 0) if counts else None
            rows.append(dict(case=name, command=args, exit=expected, tokens=tokens, streams=streams))
            print(f"PASS: {name}: exact stdout/stderr roundtrip, exit {expected}; {tokens}", flush=True)

        for tool in tools:
            (source / "App.java").write_text(valid)
            base = (["mvn", "-B", "-ntp", "-Dstyle.color=never", f"-Dmaven.repo.local={dependencies / 'm2'}"]
                    if tool == "mvn" else ["gradle", "--no-daemon", "--console=plain"])
            run(tool + "-pass", [*base, "clean", "test"], 0, ["SKIP_REASON_MARKER"])
            (source / "App.java").write_text('package fixture; public class App {\n' + "\n".join(
                f'void error_{i}(){{MISSING_{i}();}}' for i in range(40)) + '\n}\n')
            run(tool + "-compile-error", [*base, "compile" if tool == "mvn" else "compileJava"], 1,
                ["MISSING_39"])
            (source / "App.java").write_text(valid)
            prop = "-Dfixture.fail=true" if tool == "mvn" else "-PfailFixture=true"
            run(tool + "-test-failure", [*base, prop, "test"], 1, ["ASSERT_FAILURE_MARKER", "failure_identity"])
    if evidence:
        result = dict(method="Real synthetic Java builds frozen and replayed once through hook-selected adapter",
                      versions={tool: subprocess.run([tool, "--version"], env=env, capture_output=True).stdout.decode()
                                for tool in tools}, encoding="o200k_base" if tokenizer else None,
                      scope="Output content only; not billed or universal savings", cases=rows,
                      adapter_sha256={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                      for name in ["java_routes.py", "prefix_output.py", "exact_routes.py", "hook.py"]})
        (evidence / "results.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    check_java(sys.argv[1] if len(sys.argv)>1 else None)
