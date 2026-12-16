//! A pytest run as its counts, plus what pytest reports for each failure.

use crate::core::runner;
use crate::core::shell::display_args;
use crate::core::utils::{resolved_command, strip_ansi, tool_exists};
use anyhow::Result;
use std::sync::LazyLock;

pub fn run(args: &[String], verbose: u8) -> Result<i32> {
    let mut cmd = if tool_exists("pytest") {
        resolved_command("pytest")
    } else {
        let mut c = resolved_command("python");
        c.arg("-m").arg("pytest");
        c
    };

    for arg in args {
        cmd.arg(arg);
    }

    if verbose > 0 {
        eprintln!("Running: pytest {}", args.join(" "));
    }

    runner::run_filtered_with_exit(
        cmd,
        "pytest",
        &display_args(args),
        |raw, _exit_code| filter_pytest_output(raw),
        runner::RunOptions::stdout_only().tee("pytest"),
    )
}

const PYTEST_NO_TESTS: &str = "Pytest: No tests collected";

/// Where in pytest's report a line sits, by the last `=== name ===` heading.
#[derive(Clone, Copy, PartialEq, Eq)]
enum Section {
    /// Before any heading, or under "test session starts": header and progress.
    Run,
    /// FAILURES or ERRORS: the failures themselves.
    Failures,
    /// "warnings summary": counted in the summary line, shown on recall.
    Warnings,
    /// Anything else (short test summary, durations, coverage, plugins).
    Other,
}

/// rtk-plus: a test run is its counts; a failure adds what pytest reports for
/// it. Dropped: the session header, progress and `-v` records, the warnings
/// summary (its count stays in the summary line) and traceback frames inside
/// pytest, pluggy or the standard library. Kept: FAILURES and ERRORS, the
/// short test summary (skip and xfail reasons asked for with `-r`), and
/// anything unrecognized. No line is shortened. A report without a
/// conventional summary is returned byte for byte.
pub(crate) fn filter_pytest_output(output: &str) -> String {
    static SUMMARY: LazyLock<regex::Regex> = LazyLock::new(|| {
        regex::Regex::new(r"^(?:=+\s*)?(?:\d+ (?:passed|failed|skipped|xfailed|xpassed|warnings?|errors?|deselected)(?:, )?)+ in [0-9]+(?:\.[0-9]+)?s(?: \([0-9:]+\))?(?:\s*=+)?$").unwrap()
    });
    static HEADING: LazyLock<regex::Regex> =
        LazyLock::new(|| regex::Regex::new(r"^=+ (.+?) =+$").unwrap());
    static PROGRESS: LazyLock<regex::Regex> =
        LazyLock::new(|| regex::Regex::new(r"^(?:\S+\.py ?)?[.sxXFE]* *(?:\[ *\d+%\])?$").unwrap());
    static RECORD: LazyLock<regex::Regex> = LazyLock::new(|| {
        regex::Regex::new(
            r"^(?:\[gw\d+\] \[ *\d+%\] (?:PASSED|FAILED|SKIPPED|XFAIL|XPASS|ERROR) \S+|\S+::.+ (?:PASSED|FAILED|SKIPPED|XFAIL|XPASS|ERROR)(?: .*)? +\[ *\d+%\])$",
        )
        .unwrap()
    });
    const HEADER: [&str; 8] = [
        "platform ",
        "cachedir: ",
        "rootdir: ",
        "configfile: ",
        "testpaths: ",
        "plugins: ",
        "collecting ",
        "collected ",
    ];
    let cleaned = strip_ansi(output);
    let summary = cleaned.lines().find(|line| SUMMARY.is_match(line.trim()));
    let no_tests = cleaned.lines().any(|line| {
        line.trim()
            .trim_matches('=')
            .trim()
            .starts_with("no tests ran in ")
    });
    if summary.is_none() && !no_tests {
        return output.to_string();
    }
    let mut kept: Vec<String> = Vec::new();
    let mut section = Section::Run;
    let mut in_internal_frame = false;
    for line in cleaned.lines() {
        let trimmed = line.trim();
        if summary == Some(line) {
            kept.push(render_summary(trimmed, line));
            continue;
        }
        if no_tests
            && trimmed
                .trim_matches('=')
                .trim()
                .starts_with("no tests ran in ")
        {
            kept.push(format!(
                "{PYTEST_NO_TESTS}: {}",
                trimmed.trim_matches('=').trim()
            ));
            continue;
        }
        if let Some(heading) = HEADING.captures(trimmed) {
            in_internal_frame = false;
            section = match &heading[1] {
                "test session starts" => Section::Run,
                "warnings summary" => Section::Warnings,
                "FAILURES" | "ERRORS" => Section::Failures,
                _ => Section::Other,
            };
            if matches!(section, Section::Failures | Section::Other) {
                kept.push(line.to_string());
            }
            continue;
        }
        match section {
            Section::Warnings => {}
            Section::Run => {
                let noise = trimmed.is_empty()
                    || HEADER.iter().any(|prefix| line.starts_with(prefix))
                    || PROGRESS.is_match(trimmed)
                    || RECORD.is_match(trimmed);
                if !noise {
                    kept.push(line.to_string());
                }
            }
            Section::Failures => {
                if is_internal_frame(line) {
                    in_internal_frame = true;
                    continue;
                }
                if in_internal_frame
                    && (line.starts_with(' ') || line.starts_with('\t') || trimmed == "???")
                {
                    continue;
                }
                in_internal_frame = false;
                kept.push(line.to_string());
            }
            Section::Other => kept.push(line.to_string()),
        }
    }
    kept.join("\n").trim().to_string()
}

/// A long-traceback frame heading ("path:line: in func") inside pytest, pluggy
/// or the standard library. Frames of installed packages under test stay.
fn is_internal_frame(line: &str) -> bool {
    let Some((location, _)) = line.split_once(": in ") else {
        return false;
    };
    if location.starts_with(' ') || !location.contains(':') {
        return false;
    }
    if location.starts_with("<frozen ") {
        return true;
    }
    if let Some((_, package)) = location.split_once("/site-packages/") {
        return package.starts_with("_pytest/") || package.starts_with("pluggy/");
    }
    location.contains("/lib/python3.")
}

/// The summary line, condensed to "Pytest: ..." when every count is one this
/// renders; unknown or additional counts keep pytest's own line, unpadded.
fn render_summary(trimmed: &str, line: &str) -> String {
    if ["warning", "error", "deselected"]
        .iter()
        .any(|word| trimmed.contains(word))
    {
        let unpadded = trimmed.trim_matches('=').trim();
        return if unpadded.is_empty() {
            line.to_string()
        } else {
            unpadded.to_string()
        };
    }
    let counts = parse_summary_line(trimmed);
    let mut summary = format!("Pytest: {} passed", counts.passed);
    if counts.failed > 0 || counts.skipped > 0 || counts.xfailed > 0 || counts.xpassed > 0 {
        summary.push_str(&format!(", {} failed", counts.failed));
    }
    for (n, name) in [
        (counts.skipped, "skipped"),
        (counts.xfailed, "xfailed"),
        (counts.xpassed, "xpassed"),
    ] {
        if n > 0 {
            summary.push_str(&format!(", {n} {name}"));
        }
    }
    if let Some(duration) = counts.duration {
        summary.push_str(&format!(" in {duration}"));
    }
    summary
}

#[derive(Default)]
struct PytestCounts {
    passed: usize,
    failed: usize,
    skipped: usize,
    xfailed: usize,
    xpassed: usize,
    duration: Option<String>,
}

fn parse_summary_line(summary: &str) -> PytestCounts {
    let mut counts = PytestCounts {
        duration: parse_duration(summary),
        ..PytestCounts::default()
    };

    // Parse lines like "=== 4 passed, 1 failed, 2 xfailed, 1 xpassed in 0.50s ==="
    for part in summary.split(',') {
        let words: Vec<&str> = part.split_whitespace().collect();
        for (i, word) in words.iter().enumerate() {
            if i == 0 {
                continue;
            }
            let Ok(n) = words[i - 1].parse::<usize>() else {
                continue;
            };
            // Order matters: "xpassed"/"xfailed" contain "passed"/"failed".
            if word.contains("xpassed") {
                counts.xpassed = n;
            } else if word.contains("xfailed") {
                counts.xfailed = n;
            } else if word.contains("passed") {
                counts.passed = n;
            } else if word.contains("failed") {
                counts.failed = n;
            } else if word.contains("skipped") {
                counts.skipped = n;
            }
        }
    }

    counts
}

fn parse_duration(summary: &str) -> Option<String> {
    let unwrapped = summary.trim().trim_matches('=').trim();
    let (_, duration_tail) = unwrapped.rsplit_once(" in ")?;
    let duration = duration_tail.split_whitespace().next()?;
    let seconds = duration.strip_suffix('s')?;
    seconds.parse::<f64>().ok()?;
    Some(duration.to_string())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// rtk-plus: `-v` records are progress; a plugin's own line stays.
    #[test]
    fn regression_verbose_records_are_progress() {
        let input = "tests/a.py::test_one PASSED [ 50%]\nplugin marker\ntests/a.py::test_two[param with space] PASSED [100%]\n2 passed in 0.01s\n";
        assert_eq!(
            filter_pytest_output(input),
            "plugin marker\nPytest: 2 passed in 0.01s"
        );
        let xdist = "[gw0] [ 50%] PASSED tests/a.py::test_one \n[gw1] [100%] PASSED tests/a.py::test_two \n2 passed in 0.01s\n";
        assert_eq!(filter_pytest_output(xdist), "Pytest: 2 passed in 0.01s");
    }

    #[test]
    fn regression_pytest_keeps_failures_short_summary_and_counts() {
        let input = concat!(
            "=== test session starts ===\n",
            "platform darwin -- Python 3.14\nrootdir: /w\nplugins: randomly-3.0\n",
            "Using --randomly-seed=42\ncollected 5 items\n\n",
            "test.py .sx.F [100%]\n",
            "=== FAILURES ===\n___ test_bad ___\n",
            "    complete traceback context\n> assert left == right\nE AssertionError: marker\n",
            "=== warnings summary ===\ntest.py::test_warn\n",
            "  /tmp/test.py:6: UserWarning: warning marker\n    warnings.warn(\"marker\")\n",
            "=== short test summary info ===\n",
            "SKIPPED [1] test.py:3: intentional skip marker\n",
            "XFAIL test.py::test_expected - expected marker\n",
            "plugin: unknown diagnostic marker\n",
            "=== 1 failed, 2 passed, 1 skipped, 1 xfailed, 1 warning in 0.02s ===\n",
        );
        assert_eq!(
            filter_pytest_output(input),
            concat!(
                "Using --randomly-seed=42\n",
                "=== FAILURES ===\n___ test_bad ___\n",
                "    complete traceback context\n> assert left == right\nE AssertionError: marker\n",
                "=== short test summary info ===\n",
                "SKIPPED [1] test.py:3: intentional skip marker\n",
                "XFAIL test.py::test_expected - expected marker\n",
                "plugin: unknown diagnostic marker\n",
                "1 failed, 2 passed, 1 skipped, 1 xfailed, 1 warning in 0.02s",
            )
        );
    }

    /// Frames inside pytest, importlib and the standard library say nothing
    /// about the test; the error and its location do.
    #[test]
    fn regression_pytest_collection_error_drops_internal_frames() {
        let input = concat!(
            "=== ERRORS ===\n",
            "___ ERROR collecting test_c.py ___\n",
            "/v/lib/python3.14/site-packages/_pytest/python.py:508: in importtestmodule\n",
            "    mod = import_path(\n",
            "<frozen importlib._bootstrap>:1406: in _gcd_import\n",
            "    ???\n",
            "/v/lib/python3.14/site-packages/mylib/core.py:9: in load\n",
            "    raise_it()\n",
            "/opt/python/lib/python3.14/ast.py:46: in parse\n",
            "    return compile(source, filename, mode, flags,\n",
            "           ^^^^^^^\n",
            "E     File \"/w/test_c.py\", line 2\n",
            "E   SyntaxError: invalid syntax\n",
            "=== short test summary info ===\nERROR test_c.py\n",
            "!!! Interrupted: 1 error during collection !!!\n",
            "1 error in 0.08s\n",
        );
        assert_eq!(
            filter_pytest_output(input),
            concat!(
                "=== ERRORS ===\n",
                "___ ERROR collecting test_c.py ___\n",
                "/v/lib/python3.14/site-packages/mylib/core.py:9: in load\n",
                "    raise_it()\n",
                "E     File \"/w/test_c.py\", line 2\n",
                "E   SyntaxError: invalid syntax\n",
                "=== short test summary info ===\nERROR test_c.py\n",
                "!!! Interrupted: 1 error during collection !!!\n",
                "1 error in 0.08s",
            )
        );
    }

    #[test]
    fn regression_pytest_green_run_is_its_counts() {
        let input = "collected 3 items\ntests/test_a.py ... [100%]\n3 passed in 0.01s\n";
        assert_eq!(filter_pytest_output(input), "Pytest: 3 passed in 0.01s");
        let custom = "3 passed in 0.01s plugin-marker\n";
        assert_eq!(filter_pytest_output(custom), custom);
        assert!(filter_pytest_output("=== no tests ran in 1.25s ===").contains("1.25s"));
    }

    #[test]
    fn regression_pytest_unrecognized_is_raw() {
        let input = "custom reporter\nno conventional summary\nall details preserved\n";
        assert_eq!(filter_pytest_output(input), input);
    }

    #[test]
    fn regression_pytest_success_still_compresses() {
        let input = format!(
            "=== test session starts ===\ncollected 100 items\n{}\n100 passed in 0.50s\n",
            ".".repeat(100)
        );
        assert!(filter_pytest_output(&input).len() < input.len());
    }

    #[test]
    fn test_filter_pytest_all_pass() {
        let output = r#"=== test session starts ===
platform darwin -- Python 3.11.0
collected 5 items

tests/test_foo.py .....                                            [100%]

=== 5 passed in 0.50s ==="#;

        let result = filter_pytest_output(output);
        assert!(result.contains("Pytest"));
        assert!(result.contains("5 passed"));
        // rtk-plus: the session header is not part of a green run.
        assert_eq!(result, "Pytest: 5 passed in 0.50s");
    }

    #[test]
    fn test_filter_pytest_with_failures() {
        let output = r#"=== test session starts ===
collected 5 items

tests/test_foo.py ..F..                                            [100%]

=== FAILURES ===
___ test_something ___

    def test_something():
>       assert False
E       assert False

tests/test_foo.py:10: AssertionError

=== short test summary info ===
FAILED tests/test_foo.py::test_something - assert False
=== 4 passed, 1 failed in 0.50s ==="#;

        let result = filter_pytest_output(output);
        assert!(result.contains("4 passed, 1 failed"));
        assert!(result.contains("Pytest: 4 passed, 1 failed in 0.50s"));
        assert!(result.contains("test_something"));
        assert!(result.contains("assert False"));
    }

    #[test]
    fn test_filter_pytest_multiple_failures() {
        let output = r#"=== test session starts ===
collected 3 items

tests/test_foo.py FFF                                              [100%]

=== FAILURES ===
___ test_one ___
E   AssertionError: expected 5

___ test_two ___
E   ValueError: invalid value

=== short test summary info ===
FAILED tests/test_foo.py::test_one - AssertionError: expected 5
FAILED tests/test_foo.py::test_two - ValueError: invalid value
FAILED tests/test_foo.py::test_three - KeyError
=== 3 failed in 0.20s ==="#;

        let result = filter_pytest_output(output);
        assert!(result.contains("3 failed"));
        assert!(result.contains("test_one"));
        assert!(result.contains("test_two"));
        assert!(result.contains("expected 5"));
    }

    #[test]
    fn test_filter_pytest_no_tests() {
        let output = r#"=== test session starts ===
collected 0 items

=== no tests ran in 0.00s ==="#;

        let result = filter_pytest_output(output);
        assert!(result.contains("No tests collected"));
    }

    #[test]
    fn test_parse_summary_line() {
        let c = parse_summary_line("=== 5 passed in 0.50s ===");
        assert_eq!((c.passed, c.failed, c.skipped), (5, 0, 0));
        assert_eq!(c.duration.as_deref(), Some("0.50s"));

        let c = parse_summary_line("=== 4 passed, 1 failed in 0.50s ===");
        assert_eq!((c.passed, c.failed, c.skipped), (4, 1, 0));
        assert_eq!(c.duration.as_deref(), Some("0.50s"));

        let c = parse_summary_line("=== 3 passed, 1 failed, 2 skipped in 1.0s ===");
        assert_eq!((c.passed, c.failed, c.skipped), (3, 1, 2));
        assert_eq!(c.duration.as_deref(), Some("1.0s"));

        let c = parse_summary_line("=== 2 passed, 1 failed, 2 xfailed, 1 xpassed in 1.0s ===");
        assert_eq!((c.passed, c.failed, c.xfailed, c.xpassed), (2, 1, 2, 1));
        assert_eq!(c.duration.as_deref(), Some("1.0s"));
    }

    #[test]
    fn test_filter_pytest_quiet_mode_preserves_duration() {
        let output = "2 passed in 3.04s";

        assert_eq!(filter_pytest_output(output), "Pytest: 2 passed in 3.04s");
    }

    #[test]
    fn test_filter_pytest_long_run_preserves_seconds_duration() {
        let output = "2 passed in 65.12s (0:01:05)";

        assert_eq!(filter_pytest_output(output), "Pytest: 2 passed in 65.12s");
    }

    #[test]
    fn test_parse_duration_rejects_tails_that_are_not_seconds() {
        assert_eq!(
            parse_duration("=== 2 passed in 0.50s ===").as_deref(),
            Some("0.50s")
        );
        assert_eq!(
            parse_duration("2 passed in 65.12s (0:01:05)").as_deref(),
            Some("65.12s")
        );
        assert_eq!(parse_duration("=== 2 passed ==="), None);
        assert_eq!(parse_duration("2 passed in seconds"), None);
        assert_eq!(parse_duration("2 passed in 0.50"), None);
    }

    #[test]
    fn test_filter_pytest_duration_on_every_summary_shape() {
        // Wrapped long-run form with a warnings part before the duration.
        // rtk-plus: pytest's own line, without the padding.
        let output = "=== 5 passed, 2 warnings in 65.12s (0:01:05) ===";
        assert_eq!(
            filter_pytest_output(output),
            "5 passed, 2 warnings in 65.12s (0:01:05)"
        );

        // Only-skipped run takes the multi-line emit path.
        let output = "=== 3 skipped in 0.10s ===";
        assert_eq!(
            filter_pytest_output(output),
            "Pytest: 0 passed, 0 failed, 3 skipped in 0.10s"
        );

        // Quiet-mode failures line keeps its duration on the multi-line path too.
        let output = "5 failed, 1698 passed, 2 skipped in 108.89s";
        assert_eq!(
            filter_pytest_output(output),
            "Pytest: 1698 passed, 5 failed, 2 skipped in 108.89s"
        );
    }

    #[test]
    fn test_filter_pytest_preserves_all_xfail_reasons() {
        let mut lines = String::from("=== test session starts ===\ncollected 30 items\n\n");
        lines.push_str("test_x.py ");
        for _ in 0..15 {
            lines.push('x');
        }
        lines.push_str("\n\n=== short test summary info ===\n");
        for i in 0..15 {
            lines.push_str(&format!(
                "XFAIL test_x.py::test_case_{i} - known issue #{i}\n"
            ));
        }
        lines.push_str("=== 0 passed, 15 xfailed in 0.05s ===\n");

        let result = filter_pytest_output(&lines);
        let xfail_in_section = result.split("short test summary info").nth(1).unwrap_or("");
        let listed = xfail_in_section
            .lines()
            .filter(|l| l.trim().starts_with("XFAIL"))
            .count();
        assert_eq!(listed, 15, "every xfail reason must remain: {result}");
    }

    #[test]
    fn test_filter_pytest_xfail_xpass() {
        let output = r#"=== test session starts ===
collected 5 items

test_math.py ..xxX                                                 [100%]

=== short test summary info ===
XFAIL test_math.py::test_division_by_zero - known bug in division
XFAIL test_math.py::test_float_precision - float precision issue — bug #42
XPASS test_math.py::test_unexpected_pass - this should fail but currently passes
=== 2 passed, 2 xfailed, 1 xpassed in 0.05s ==="#;

        let result = filter_pytest_output(output);
        assert!(result.contains("xfailed"), "got: {result}");
        assert!(result.contains("xpassed"), "got: {result}");
        assert!(result.contains("XPASS"), "got: {result}");
        assert!(result.contains("float precision"), "got: {result}");
        assert!(result.contains("test_division_by_zero"), "got: {result}");
    }

    #[test]
    fn test_filter_pytest_quiet_mode_failures() {
        // In -q mode, the final summary line has NO === wrapper
        // This was causing "No tests collected" to be reported incorrectly
        let output = r#"=== test session starts ===
platform linux -- Python 3.12.11, pytest-8.1.0
collected 1705 items

.......F.......

=== FAILURES ===
___ test_something ___

E   AssertionError: expected True

=== short test summary info ===
FAILED tests/test_foo.py::test_something - AssertionError
5 failed, 1698 passed, 2 skipped in 108.89s"#;

        let result = filter_pytest_output(output);
        assert!(
            !result.contains("No tests collected"),
            "Should not report 'No tests collected' when tests ran. Got: {}",
            result
        );
        assert!(
            result.contains("1698") || result.contains("5 failed"),
            "Should show actual test counts. Got: {}",
            result
        );
    }

    #[test]
    fn test_filter_pytest_only_skipped() {
        // If only skipped tests, should NOT say "No tests collected"
        let output = r#"=== test session starts ===
collected 3 items

=== 3 skipped in 0.10s ==="#;

        let result = filter_pytest_output(output);
        assert!(
            !result.contains("No tests collected"),
            "Should not say 'No tests collected' when tests were skipped. Got: {}",
            result
        );
    }
}
