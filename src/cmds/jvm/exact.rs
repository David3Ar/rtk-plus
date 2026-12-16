//! rtk-plus: lossless route for finite Gradle builds.
//!
//! An eligible call runs once, keeps its exit code, and passes stdout and
//! stderr through the reversible prefix codec: a `File.java:` location (or a
//! test class) that repeats is printed once in a dictionary. Every other byte
//! is kept, or the raw bytes come back. Calls outside the reviewed tasks and
//! flags keep the upstream filters. Test runs (`test`, `check`, `--tests`) do
//! not get here: `gradlew_cmd::run` sends them to `test_report` first.
//!
//! Maven stays with upstream: its filter keeps every diagnostic in fewer bytes
//! (`routes.py` maven-compile-error: 3062 bytes upstream vs 3451 lossless).
//! Short log flags (`-i`, `-d`, `-s`, `-S`) stay with upstream too: unlike
//! their long forms, upstream filters them and their output was not measured.

use regex::Regex;
use std::sync::LazyLock;

pub const GRADLE: &str = "gradle";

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

const GRADLE_FLAGS: [&str; 15] = [
    "--no-daemon",
    "--daemon",
    "--offline",
    "--stacktrace",
    "--full-stacktrace",
    "--info",
    "--debug",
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

/// Arguments after `gradle`/`gradlew` form a reviewed finite build. A
/// property naming a machine or report output is an exact interface, so it
/// stays with upstream.
pub fn gradle_eligible(args: &[String]) -> bool {
    let mut targets = 0;
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        if GRADLE_VALUES.contains(&arg) {
            index += 1;
            if args.get(index).is_none_or(|value| value.starts_with('-')) {
                return false;
            }
        } else if GRADLE_FLAGS.contains(&arg) {
        } else if arg.starts_with("-D") || arg.starts_with("-P") {
            if arg.len() <= 2 || MACHINE_PROPERTY.is_match(arg) {
                return false;
            }
        } else if arg.starts_with(['-', '@']) {
            return false;
        } else {
            if !TASKS.contains(&arg.rsplit(':').next().unwrap_or(arg)) {
                return false;
            }
            targets += 1;
        }
        index += 1;
    }
    targets > 0
}

// Python's `\w` is `str.isalnum()` plus `_`; for Java class names the two agree.
static GRADLE_RECORD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^((?:.+?\.java:)|(?:(?:[\w$]+\.)*[\w$]+Test > ))(.*)$").expect("valid regex")
});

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
            "build -i",
            "build -d",
            "build -s",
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
        for (case, stream) in [
            ("gradle-compile-error", "stdout"),
            ("gradle-compile-error", "stderr"),
        ] {
            let native = golden(case, &format!("native.{stream}"));
            let packed = prefix_codec::compact(&native, GRADLE, gradle_split);
            assert_eq!(
                packed,
                golden(case, &format!("legacy.{stream}")),
                "{case} {stream}"
            );
            assert_eq!(prefix_codec::expand(&packed, GRADLE), native, "{case}");
        }
    }
}
