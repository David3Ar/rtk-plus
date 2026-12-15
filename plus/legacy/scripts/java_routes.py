"""Finite Maven/Gradle build routes and exact sharing of diagnostic prefixes."""
from pathlib import Path
import re

import prefix_output

MAVEN = {"mvn", "mvnw"}
GRADLE = {"gradle", "gradlew"}
GOALS = {"validate", "initialize", "compile", "test-compile", "test", "package", "verify", "clean"}
TASKS = {"build", "test", "check", "assemble", "classes", "testClasses", "compileJava",
         "compileTestJava", "clean", "jar"}
PATTERNS = {
    "maven": re.compile(r"((?:\[(?:ERROR|WARNING|INFO|DEBUG)\] )?[^\n]+?\.java:)(.*)"),
    "gradle": re.compile(r"((?:[^\n]+?\.java:)|(?:(?:[\w$]+\.)*[\w$]+Test > ))(.*)"),
}


def kind(args):
    if not args:
        return None
    name = Path(args[0]).name
    return "maven" if name in MAVEN else "gradle" if name in GRADLE else None


def eligible(args):
    family = kind(args)
    if not family:
        return False
    if family == "maven":
        flags = {"-B", "--batch-mode", "-ntp", "--no-transfer-progress", "-q", "--quiet",
                 "-e", "--errors", "-X", "--debug", "-o", "--offline", "-U", "--update-snapshots",
                 "-am", "--also-make", "-amd", "--also-make-dependents", "--fail-at-end"}
        values = {"-f", "--file", "-pl", "--projects", "-T", "--threads"}
    else:
        flags = {"--no-daemon", "--daemon", "--offline", "--stacktrace", "--full-stacktrace",
                 "-s", "-S", "--info", "-i", "--debug", "-d", "--quiet", "-q",
                 "--rerun-tasks", "--no-build-cache", "--build-cache", "--no-configuration-cache"}
        values = {"-p", "--project-dir", "-g", "--gradle-user-home", "--tests", "-x", "--exclude-task"}
    targets = []
    index = 1
    while index < len(args):
        arg = args[index]
        if arg in values:
            index += 1
            if index >= len(args) or args[index].startswith("-"):
                return False
        elif arg in flags or (family == "gradle" and arg in {"--console=plain", "--warning-mode=all"}):
            pass
        elif arg.startswith("-D") or (family == "gradle" and arg.startswith("-P")):
            # Explicit machine/output properties are exact interfaces, not log presentation.
            if len(arg) <= 2 or re.search(r"(?:json|xml|sarif|output|report)", arg, re.I):
                return False
        elif arg.startswith("-") or arg.startswith("@"):
            return False
        else:
            target = arg.rsplit(":", 1)[-1]
            if (arg not in GOALS if family == "maven" else target not in TASKS):
                return False
            targets.append(arg)
        index += 1
    return bool(targets)


def compact(raw, family):
    return prefix_output.compact(raw, family, PATTERNS[family])


def expand(raw, family):
    return prefix_output.expand(raw, family)
