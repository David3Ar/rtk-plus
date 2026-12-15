//! rtk-plus: lossless routes for finite Maven and Gradle builds.
//!
//! An eligible call runs once, keeps its exit code, and passes stdout and
//! stderr through the reversible prefix codec: a `File.java:` location (or a
//! Gradle test class) that repeats is printed once in a dictionary. Every other
//! byte is kept, or the raw bytes come back. Calls outside the reviewed goals,
//! tasks and flags keep the upstream filters.

use regex::Regex;
use std::sync::LazyLock;

pub const MAVEN: &str = "maven";
pub const GRADLE: &str = "gradle";

const GOALS: [&str; 8] = [
    "validate",
    "initialize",
    "compile",
    "test-compile",
    "test",
    "package",
    "verify",
    "clean",
];
const TASKS: [&str; 10] = [
    "build",
    "test",
    "check",
    "assemble",
    "classes",
    "testClasses",
    "compileJava",
    "compileTestJava",
    "clean",
    "jar",
];

const MAVEN_FLAGS: [&str; 19] = [
    "-B",
    "--batch-mode",
    "-ntp",
    "--no-transfer-progress",
    "-q",
    "--quiet",
    "-e",
    "--errors",
    "-X",
    "--debug",
    "-o",
    "--offline",
    "-U",
    "--update-snapshots",
    "-am",
    "--also-make",
    "-amd",
    "--also-make-dependents",
    "--fail-at-end",
];
const MAVEN_VALUES: [&str; 6] = ["-f", "--file", "-pl", "--projects", "-T", "--threads"];
const GRADLE_FLAGS: [&str; 19] = [
    "--no-daemon",
    "--daemon",
    "--offline",
    "--stacktrace",
    "--full-stacktrace",
    "-s",
    "-S",
    "--info",
    "-i",
    "--debug",
    "-d",
    "--quiet",
    "-q",
    "--rerun-tasks",
    "--no-build-cache",
    "--build-cache",
    "--no-configuration-cache",
    "--console=plain",
    "--warning-mode=all",
];
const GRADLE_VALUES: [&str; 7] = [
    "-p",
    "--project-dir",
    "-g",
    "--gradle-user-home",
    "--tests",
    "-x",
    "--exclude-task",
];

static MACHINE_PROPERTY: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)json|xml|sarif|output|report").expect("valid regex"));

/// `args` follow `mvn`/`gradle`. A property naming a machine or report output
/// is an exact interface, so it stays native.
fn eligible(args: &[String], maven: bool) -> bool {
    let (flags, values): (&[&str], &[&str]) = if maven {
        (&MAVEN_FLAGS, &MAVEN_VALUES)
    } else {
        (&GRADLE_FLAGS, &GRADLE_VALUES)
    };
    let mut targets = 0;
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        if values.contains(&arg) {
            index += 1;
            if args.get(index).is_none_or(|value| value.starts_with('-')) {
                return false;
            }
        } else if flags.contains(&arg) {
        } else if arg.starts_with("-D") || (!maven && arg.starts_with("-P")) {
            if arg.len() <= 2 || MACHINE_PROPERTY.is_match(arg) {
                return false;
            }
        } else if arg.starts_with(['-', '@']) {
            return false;
        } else {
            let known = if maven {
                GOALS.contains(&arg)
            } else {
                TASKS.contains(&arg.rsplit(':').next().unwrap_or(arg))
            };
            if !known {
                return false;
            }
            targets += 1;
        }
        index += 1;
    }
    targets > 0
}

/// Arguments after `mvn` form a reviewed finite build.
pub fn maven_eligible(args: &[String]) -> bool {
    eligible(args, true)
}

/// Arguments after `gradle`/`gradlew` form a reviewed finite build.
pub fn gradle_eligible(args: &[String]) -> bool {
    eligible(args, false)
}

static MAVEN_RECORD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^((?:\[(?:ERROR|WARNING|INFO|DEBUG)\] )?.+?\.java:)(.*)$").expect("valid regex")
});
// Python's `\w` is `str.isalnum()` plus `_`; for Java class names the two agree.
static GRADLE_RECORD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^((?:.+?\.java:)|(?:(?:[\w$]+\.)*[\w$]+Test > ))(.*)$").expect("valid regex")
});

/// End of the shareable `[LEVEL] path/File.java:` prefix of a Maven line.
pub fn maven_split(line: &str) -> Option<usize> {
    MAVEN_RECORD.captures(line)?.get(1).map(|m| m.end())
}

/// End of the shareable `File.java:` or `pkg.SomeTest > ` prefix of a Gradle line.
pub fn gradle_split(line: &str) -> Option<usize> {
    GRADLE_RECORD.captures(line)?.get(1).map(|m| m.end())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::prefix_codec;
    use std::path::Path;

    fn argv(words: &str) -> Vec<String> {
        words.split_whitespace().map(String::from).collect()
    }

    #[test]
    fn reviewed_maven_builds_are_eligible() {
        for line in [
            "compile",
            "-B -ntp -Dmaven.repo.local=/tmp/m2 compile",
            "clean verify -pl core -am",
            "-q -T 4 test-compile",
        ] {
            assert!(maven_eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn other_maven_forms_keep_upstream() {
        for line in [
            "",
            "-B",
            "install",
            "dependency:tree",
            "compile -DoutputFile=x",
            "compile -Dsurefire.reportFormat=xml",
            "compile -D",
            "compile -pl",
            "compile -pl -am",
            "compile --settings s.xml",
            "compile @args",
        ] {
            assert!(!maven_eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn reviewed_gradle_builds_are_eligible() {
        for line in [
            "build",
            "--no-daemon --offline --console=plain compileJava",
            ":app:test --tests com.example.FooTest",
            "check -x lint -Pci=true --warning-mode=all",
        ] {
            assert!(gradle_eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn other_gradle_forms_keep_upstream() {
        for line in [
            "",
            "--console=rich build",
            "dependencies",
            "assembleDebug",
            "build -PreportDir=x",
            "build --scan",
            "build -p",
        ] {
            assert!(!gradle_eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn splits_match_the_legacy_patterns() {
        assert_eq!(
            maven_split("[ERROR] /src/main/java/a/App.java:[3,8] cannot find symbol"),
            Some("[ERROR] /src/main/java/a/App.java:".len())
        );
        assert_eq!(maven_split("[INFO] BUILD FAILURE"), None);
        assert_eq!(
            gradle_split("/w/src/main/java/a/App.java:3: error: x"),
            Some("/w/src/main/java/a/App.java:".len())
        );
        assert_eq!(
            gradle_split("com.example.FooTest > adds() FAILED"),
            Some("com.example.FooTest > ".len())
        );
        assert_eq!(gradle_split("BUILD FAILED in 1s"), None);
    }

    fn golden(case: &str, file: &str) -> Vec<u8> {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("src/cmds/jvm/testdata")
            .join(case)
            .join(file);
        std::fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
    }

    #[test]
    fn matches_legacy_bytes() {
        for (case, stream, kind, split) in [
            (
                "maven-compile-error",
                "stdout",
                MAVEN,
                maven_split as fn(&str) -> _,
            ),
            ("gradle-compile-error", "stdout", GRADLE, gradle_split),
            ("gradle-compile-error", "stderr", GRADLE, gradle_split),
        ] {
            let native = golden(case, &format!("native.{stream}"));
            let packed = prefix_codec::compact(&native, kind, split);
            assert_eq!(
                packed,
                golden(case, &format!("legacy.{stream}")),
                "{case} {stream}"
            );
            assert_eq!(prefix_codec::expand(&packed, kind), native, "{case}");
        }
    }
}
