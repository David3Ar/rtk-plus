//! rtk-plus: Gradle test runs under the test-run rule.
//!
//! A green run is one counts line, a red run adds every failed test with its
//! message and location. Gradle's console has neither: a green run prints no
//! count, and its default `exceptionFormat` prints a failure as
//! `AssertionFailedError at FooTest.java:12`, without the message. Both are in
//! the JUnit XML reports the run itself just wrote under `build/test-results`,
//! so those reports (and only those, by modification time) fill the gaps.
//! Lines this filter does not know are kept.

use quick_xml::events::{BytesStart, Event};
use regex::Regex;
use std::collections::HashMap;
use std::path::Path;
use std::sync::LazyLock;
use std::time::SystemTime;

use crate::cmds::dotnet::dotnet_trx::xml_reader;

/// Lines of a failure message that are shown; a longer message is cut with a
/// pointer to the raw output.
const MESSAGE_LINES: usize = 6;

/// What the JUnit XML reports written during this run say.
#[derive(Debug, Default, PartialEq)]
pub struct Reports {
    pub tests: usize,
    pub failed: usize,
    pub skipped: usize,
    /// `(simple class name, test name)` → failure message.
    pub messages: HashMap<(String, String), String>,
}

/// Reads every `build/test-results/**/TEST-*.xml` below `root` that was
/// modified at or after `since`.
pub fn collect(root: &Path, since: SystemTime) -> Reports {
    let mut reports = Reports::default();
    let walker = walkdir::WalkDir::new(root)
        .max_depth(10)
        .into_iter()
        .filter_entry(|entry| {
            let name = entry.file_name().to_string_lossy();
            entry.depth() == 0
                || !(entry.file_type().is_dir()
                    && (name.starts_with('.') || matches!(name.as_ref(), "node_modules" | "src")))
        });
    for entry in walker.flatten() {
        let path = entry.path();
        let name = entry.file_name().to_string_lossy();
        if !(name.starts_with("TEST-") && name.ends_with(".xml")) {
            continue;
        }
        if !path.components().any(|c| c.as_os_str() == "test-results") {
            continue;
        }
        let fresh = entry
            .metadata()
            .ok()
            .and_then(|meta| meta.modified().ok())
            .is_some_and(|modified| modified >= since);
        if !fresh {
            continue;
        }
        if let Ok(content) = std::fs::read_to_string(path) {
            read_report(&content, &mut reports);
        }
    }
    reports
}

fn attr(start: &BytesStart<'_>, key: &str) -> Option<String> {
    start
        .attributes()
        .flatten()
        .find(|a| a.key.local_name().as_ref() == key)
        .and_then(|a| {
            a.normalized_value(quick_xml::XmlVersion::Implicit1_0)
                .ok()
                .map(|v| v.into_owned())
        })
}

fn count(start: &BytesStart<'_>, key: &str) -> usize {
    attr(start, key).and_then(|v| v.parse().ok()).unwrap_or(0)
}

fn simple_class(classname: &str) -> String {
    classname
        .rsplit(['.', '$'])
        .next()
        .unwrap_or(classname)
        .to_string()
}

/// Adds one JUnit XML report to `reports`.
pub fn read_report(content: &str, reports: &mut Reports) {
    let mut reader = xml_reader(content);
    let mut case: Option<(String, String)> = None;
    loop {
        match reader.read_event() {
            Ok(Event::Start(e)) | Ok(Event::Empty(e)) => match e.local_name().as_ref() {
                "testsuite" => {
                    reports.tests += count(&e, "tests");
                    reports.failed += count(&e, "failures") + count(&e, "errors");
                    reports.skipped += count(&e, "skipped");
                }
                "testcase" => {
                    case = Some((
                        simple_class(&attr(&e, "classname").unwrap_or_default()),
                        attr(&e, "name").unwrap_or_default(),
                    ));
                }
                "failure" | "error" => {
                    if let (Some(key), Some(message)) = (case.clone(), attr(&e, "message")) {
                        reports.messages.entry(key).or_insert(message);
                    }
                }
                _ => {}
            },
            Ok(Event::Eof) | Err(_) => break,
            _ => {}
        }
    }
}

static TEST_RESULT: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^(\S.*?) > (.+) (FAILED|SKIPPED|PASSED)$").unwrap());
static SHORT_FAILURE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^\s+(\S+) at (\S+:\d+)$").unwrap());
static COUNTS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(\d+) tests? completed(?:, (\d+) failed)?(?:, (\d+) skipped)?$").unwrap()
});
static NOISE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"^(?:> Task :|\d+ actionable tasks?|Starting a Gradle Daemon|Daemon will be stopped|To honour the JVM settings|Reusing configuration cache|Configuration cache entry|Calculating task graph|\* Try:|> Run with --|> Get more help at|Welcome to Gradle|Here are the highlights|For more details see|Consider enabling configuration cache)",
    )
    .unwrap()
});
/// A test task that did not run its tests (`UP-TO-DATE`, `FROM-CACHE`, ...).
static TEST_TASK_IDLE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^> Task :(?:\S*:)?test (UP-TO-DATE|FROM-CACHE|NO-SOURCE|SKIPPED)$").unwrap()
});
static BUILD_STATUS: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^BUILD (?:SUCCESSFUL|FAILED)").unwrap());
static FRAMEWORK_FRAME: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^\s+at (?:org\.junit\.|junit\.|org\.gradle\.|java\.base/|jdk\.internal\.|sun\.|java\.lang\.reflect\.)").unwrap()
});

/// The failing-tests boilerplate Gradle prints after the failures themselves.
const BOILERPLATE: [&str; 3] = [
    "FAILURE: Build failed with an exception.",
    "* What went wrong:",
    "> There were failing tests.",
];

fn message_lines(message: &str) -> Vec<String> {
    let lines: Vec<&str> = message.lines().collect();
    let mut shown: Vec<String> = lines
        .iter()
        .take(MESSAGE_LINES)
        .map(|l| format!("    {}", l.trim_end()))
        .collect();
    if lines.len() > MESSAGE_LINES {
        shown.push(format!(
            "    … +{} more message lines",
            lines.len() - MESSAGE_LINES
        ));
    }
    shown
}

/// The output of a Gradle run that executed tests, summarized with `reports`.
pub fn filter(output: &str, reports: &Reports) -> String {
    let cleaned = crate::core::utils::strip_ansi(output);
    let mut failures: Vec<String> = Vec::new();
    let mut other: Vec<String> = Vec::new();
    let mut text_counts: Option<(usize, usize, usize)> = None;
    let mut build_line: Option<String> = None;
    let mut current: Option<(String, String)> = None;
    let mut in_welcome = false;
    let mut idle: Option<String> = None;

    for line in cleaned.lines() {
        let line = line.trim_end();
        if line.starts_with("Welcome to Gradle") {
            in_welcome = true;
            continue;
        }
        if in_welcome {
            in_welcome = !line.is_empty();
            continue;
        }
        if let Some(caps) = TEST_TASK_IDLE.captures(line) {
            idle = Some(caps[1].to_string());
            continue;
        }
        if let Some(caps) = TEST_RESULT.captures(line) {
            current = None;
            if &caps[3] == "FAILED" {
                let class = caps[1].rsplit(" > ").next().unwrap_or(&caps[1]).to_string();
                current = Some((simple_class(&class), caps[2].to_string()));
                failures.push(line.to_string());
            }
            continue;
        }
        if let Some(key) = &current {
            if line.starts_with(char::is_whitespace) && !line.trim().is_empty() {
                if FRAMEWORK_FRAME.is_match(line) {
                    continue;
                }
                match (SHORT_FAILURE.captures(line), reports.messages.get(key)) {
                    (Some(caps), Some(message)) => {
                        failures.extend(message_lines(message));
                        failures.push(format!("        at {}", &caps[2]));
                    }
                    _ => failures.push(line.to_string()),
                }
                continue;
            }
            current = None;
        }
        if let Some(caps) = COUNTS.captures(line) {
            let number = |i: usize| caps.get(i).map_or(0, |m| m.as_str().parse().unwrap_or(0));
            text_counts = Some((number(1), number(2), number(3)));
            continue;
        }
        if BUILD_STATUS.is_match(line) {
            build_line = Some(line.to_string());
            continue;
        }
        if NOISE.is_match(line) {
            continue;
        }
        if line.is_empty() && other.last().is_none_or(|l: &String| l.is_empty()) {
            continue;
        }
        other.push(line.to_string());
    }

    // The failing-tests explanation repeats what the failures above already say.
    if !failures.is_empty() {
        let explains_tests = |l: &String| {
            BOILERPLATE.iter().any(|b| l.starts_with(b))
                || (l.starts_with("Execution failed for task '") && l.ends_with("test'."))
        };
        other.retain(|l| !explains_tests(l));
    }
    while other.last().is_some_and(|l| l.is_empty()) {
        other.pop();
    }
    while other.first().is_some_and(|l| l.is_empty()) {
        other.remove(0);
    }

    let counts = if reports.tests > 0 {
        Some((reports.tests, reports.failed, reports.skipped))
    } else {
        text_counts
    };
    let mut summary = match counts {
        Some((tests, failed, skipped)) => {
            let mut s = format!(
                "Gradle test: {} passed",
                tests.saturating_sub(failed + skipped)
            );
            if failed > 0 {
                s.push_str(&format!(", {failed} failed"));
            }
            if skipped > 0 {
                s.push_str(&format!(", {skipped} skipped"));
            }
            if let Some(build) = &build_line {
                s.push_str(&format!(" ({build})"));
            }
            s
        }
        None => match (&idle, &build_line) {
            (Some(state), Some(build)) => format!("Gradle test: {state}, no tests ran ({build})"),
            _ => build_line.clone().unwrap_or_default(),
        },
    };
    if counts.is_none() && build_line.is_none() {
        summary.clear();
    }

    let mut parts: Vec<String> = Vec::new();
    if !summary.is_empty() {
        parts.push(summary);
    }
    if !failures.is_empty() {
        parts.push(failures.join("\n"));
    }
    if !other.is_empty() {
        parts.push(other.join("\n"));
    }
    parts.join("\n\n")
}

#[cfg(test)]
mod tests {
    use super::*;

    const RED: &str = "To honour the JVM settings for this build a single-use Daemon process will be forked.\nDaemon will be stopped at the end of the build \n> Task :compileJava NO-SOURCE\n> Task :testClasses\n\n> Task :test FAILED\n\nBrokenTest > totals() FAILED\n    org.opentest4j.AssertionFailedError at BrokenTest.java:5\n\nBrokenTest > names() FAILED\n    org.opentest4j.AssertionFailedError at BrokenTest.java:6\n\n27 tests completed, 2 failed\n\nFAILURE: Build failed with an exception.\n\n* What went wrong:\nExecution failed for task ':test'.\n> There were failing tests. See the report at: file:///tmp/p/build/reports/tests/test/index.html\n\n* Try:\n> Run with --scan to get full insights from a Build Scan (powered by Develocity).\n\nBUILD FAILED in 2s\n2 actionable tasks: 2 executed\n";

    const XML: &str = r#"<?xml version="1.0" encoding="UTF-8"?>
<testsuite name="com.example.deep.BrokenTest" tests="3" skipped="0" failures="2" errors="0">
  <testcase name="totals()" classname="com.example.deep.BrokenTest" time="0.008">
    <failure message="org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER totals ==&gt; expected: &lt;42&gt; but was: &lt;41&gt;" type="org.opentest4j.AssertionFailedError">trace</failure>
  </testcase>
  <testcase name="fine()" classname="com.example.deep.BrokenTest" time="0.0"/>
  <testcase name="names()" classname="com.example.deep.BrokenTest" time="0.001">
    <failure message="org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER names" type="x">trace</failure>
  </testcase>
</testsuite>
"#;

    #[test]
    fn report_counts_and_messages() {
        let mut reports = Reports::default();
        read_report(XML, &mut reports);
        assert_eq!((reports.tests, reports.failed, reports.skipped), (3, 2, 0));
        assert_eq!(
            reports.messages[&("BrokenTest".to_string(), "totals()".to_string())],
            "org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER totals ==> expected: <42> but was: <41>"
        );
    }

    #[test]
    fn red_run_keeps_each_failure_with_message_and_location() {
        let mut reports = Reports::default();
        read_report(XML, &mut reports);
        reports.tests = 27; // the other suites' reports
        let out = filter(RED, &reports);
        assert_eq!(
            out,
            "Gradle test: 25 passed, 2 failed (BUILD FAILED in 2s)\n\n\
             BrokenTest > totals() FAILED\n    \
             org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER totals ==> expected: <42> but was: <41>\n        \
             at BrokenTest.java:5\n\
             BrokenTest > names() FAILED\n    \
             org.opentest4j.AssertionFailedError: GRADLE_FAIL_MARKER names\n        \
             at BrokenTest.java:6"
        );
    }

    #[test]
    fn red_run_without_reports_keeps_gradle_lines() {
        let out = filter(RED, &Reports::default());
        assert!(out.starts_with("Gradle test: 25 passed, 2 failed (BUILD FAILED in 2s)"));
        assert!(out.contains("    org.opentest4j.AssertionFailedError at BrokenTest.java:5"));
        assert!(!out.contains("What went wrong"), "{out}");
    }

    #[test]
    fn green_run_is_its_counts() {
        let raw = "> Task :compileTestJava\n> Task :test\n\nBUILD SUCCESSFUL in 3s\n3 actionable tasks: 3 executed\n";
        let reports = Reports {
            tests: 27,
            ..Reports::default()
        };
        assert_eq!(
            filter(raw, &reports),
            "Gradle test: 27 passed (BUILD SUCCESSFUL in 3s)"
        );
        // No report was written: nothing to count.
        assert_eq!(filter(raw, &Reports::default()), "BUILD SUCCESSFUL in 3s");
        let cached = "> Task :app:test UP-TO-DATE\n\nBUILD SUCCESSFUL in 1s\n\nConsider enabling configuration cache to speed up this build: https://x\n";
        assert_eq!(
            filter(cached, &Reports::default()),
            "Gradle test: UP-TO-DATE, no tests ran (BUILD SUCCESSFUL in 1s)"
        );
    }

    #[test]
    fn full_exception_format_drops_framework_frames_and_keeps_other_failures() {
        let raw = "FooTest > adds() FAILED\n    java.lang.AssertionError: expected 3\n        at org.junit.Assert.fail(Assert.java:89)\n        at com.example.FooTest.adds(FooTest.java:12)\n        at java.base/jdk.internal.reflect.Method.invoke(Method.java:580)\n\n1 test completed, 1 failed\n\nFAILURE: Build failed with an exception.\n\n* What went wrong:\nExecution failed for task ':compileJava'.\n> Compilation failed; see the compiler output below.\n\nBUILD FAILED in 1s\n";
        let out = filter(raw, &Reports::default());
        assert!(
            out.contains("    java.lang.AssertionError: expected 3"),
            "{out}"
        );
        assert!(out.contains("at com.example.FooTest.adds(FooTest.java:12)"));
        assert!(!out.contains("org.junit.Assert.fail"), "{out}");
        assert!(!out.contains("Method.invoke"), "{out}");
        assert!(
            out.contains("Execution failed for task ':compileJava'."),
            "{out}"
        );
        assert!(out.contains("> Compilation failed"), "{out}");
    }

    #[test]
    fn long_message_is_cut_with_a_count() {
        let message = (0..10)
            .map(|i| format!("line {i}"))
            .collect::<Vec<_>>()
            .join("\n");
        let shown = message_lines(&message);
        assert_eq!(shown.len(), MESSAGE_LINES + 1);
        assert_eq!(shown.last().unwrap(), "    … +4 more message lines");
    }
}
