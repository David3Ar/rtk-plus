//! Compresses recognized pytest progress while retaining full diagnostics.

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
/// Only remove recognized session/progress boilerplate before diagnostic sections.
/// A custom reporter without a conventional summary is returned byte for byte.
pub(crate) fn filter_pytest_output(output: &str) -> String {
    static SUMMARY: LazyLock<regex::Regex> = LazyLock::new(|| {
        regex::Regex::new(r"^(?:=+\s*)?(?:\d+ (?:passed|failed|skipped|xfailed|xpassed|warnings?|errors?|deselected)(?:, )?)+ in [0-9]+(?:\.[0-9]+)?s(?: \([0-9:]+\))?(?:\s*=+)?$").unwrap()
    });
    static PROGRESS: LazyLock<regex::Regex> =
        LazyLock::new(|| regex::Regex::new(r"^\.+(?:\s+\[\s*\d+%\])?$").unwrap());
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
    let mut kept = Vec::new();
    let mut diagnostics = false;
    for line in cleaned.lines() {
        let trimmed = line.trim();
        if trimmed.starts_with('=')
            && !trimmed.contains("test session starts")
            && summary != Some(line)
        {
            diagnostics = true;
        }
        if summary == Some(line) {
            let counts = parse_summary_line(trimmed);
            // Unknown/additional outcome counts remain in the original summary.
            if !["warning", "error", "deselected"]
                .iter()
                .any(|word| trimmed.contains(word))
            {
                let mut summary = format!("Pytest: {} passed", counts.passed);
                if counts.failed > 0
                    || counts.skipped > 0
                    || counts.xfailed > 0
                    || counts.xpassed > 0
                {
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
                kept.push(summary);
            } else {
                kept.push(line.to_string());
            }
        } else if !diagnostics
            && (trimmed.contains("test session starts") && trimmed.starts_with('=')
                || PROGRESS.is_match(trimmed))
        {
            continue;
        } else if no_tests
            && trimmed
                .trim_matches('=')
                .trim()
                .starts_with("no tests ran in ")
        {
            kept.push(format!(
                "{PYTEST_NO_TESTS}: {}",
                trimmed.trim_matches('=').trim()
            ));
        } else {
            kept.push(line.to_string());
        }
    }
    compact_verbose_records(&kept).join("\n").trim().to_string()
}

/// Share only consecutive, strictly recognized file/outcome prefixes.
/// Each suffix is still a complete test identity relative to the explicit header.
fn compact_verbose_records(lines: &[String]) -> Vec<String> {
    static RECORD: LazyLock<regex::Regex> = LazyLock::new(|| {
        regex::Regex::new(
            r"^([^\r\n]+?\.py)::(.+?) (PASSED|FAILED|SKIPPED|XFAIL|XPASS)\s+\[\s*(\d+)%\]$",
        )
        .unwrap()
    });
    let mut output = Vec::new();
    let mut index = 0;
    while index < lines.len() {
        if lines[index].trim_start().starts_with('=') {
            output.extend_from_slice(&lines[index..]);
            break;
        }
        let Some(first) = RECORD.captures(&lines[index]) else {
            output.push(lines[index].clone());
            index += 1;
            continue;
        };
        let mut end = index + 1;
        while end < lines.len() {
            match RECORD.captures(&lines[end]) {
                Some(next) if next[1] == first[1] && next[3] == first[3] => end += 1,
                _ => break,
            }
        }
        if end - index < 2 {
            output.push(lines[index].clone());
        } else {
            output.push(format!("{}:: {}", &first[1], &first[3]));
            for line in &lines[index..end] {
                let record = RECORD.captures(line).unwrap();
                output.push(format!("  {} [{}%]", &record[2], &record[4]));
            }
        }
        index = end;
    }
    output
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

    #[test]
    fn regression_verbose_records_group_reversibly() {
        let input = "tests/a.py::test_one PASSED [ 50%]\ntests/a.py::test_two[param with space] PASSED [100%]\n2 passed in 0.01s\n";
        let result = filter_pytest_output(input);
        assert!(result.contains("tests/a.py:: PASSED"), "{result}");
        assert!(result.contains("test_one [50%]"));
        assert!(result.contains("test_two[param with space] [100%]"));
        let unknown = "tests/a.py::test_one PASSED [ 50%]\nplugin marker\ntests/a.py::test_two PASSED [100%]\n2 passed in 0.01s\n";
        assert!(filter_pytest_output(unknown).contains("plugin marker"));
        let diagnostics = "=== FAILURES ===\ntests/a.py::test_one PASSED [50%]\ntests/a.py::test_two PASSED [100%]\n1 failed in 0.01s\n";
        assert!(filter_pytest_output(diagnostics).contains("tests/a.py::test_one PASSED [50%]"));
    }

    #[test]
    fn regression_preserves_pytest_diagnostic_blocks_and_unknown_output() {
        let input = concat!(
            ".sx.F [100%]\n",
            "=== FAILURES ===\n___ test_bad ___\n",
            "    complete traceback context\n> assert left == right\nE AssertionError: marker\n",
            "=== warnings summary ===\ntest.py::test_warn\n",
            "  /tmp/test.py:6: UserWarning: warning marker\n    warnings.warn(\"marker\")\n",
            "=== short test summary info ===\n",
            "SKIPPED [1] test.py:3: intentional skip marker\n",
            "XFAIL test.py::test_expected - expected marker\n",
            "plugin: unknown diagnostic marker\n",
            "1 failed, 2 passed, 1 skipped, 1 xfailed, 1 warning in 0.02s\n",
        );
        let result = filter_pytest_output(input);
        for marker in [
            "complete traceback context",
            "warning marker",
            "warnings.warn",
            "intentional skip marker",
            "expected marker",
            "unknown diagnostic marker",
            "1 warning",
        ] {
            assert!(result.contains(marker), "missing {marker}: {result}");
        }
    }

    #[test]
    fn regression_pytest_keeps_file_identity_collection_and_unknown_summary_tail() {
        let input = "collected 3 items\ntests/test_a.py ... [100%]\n3 passed in 0.01s\n";
        let result = filter_pytest_output(input);
        assert!(result.contains("collected 3 items"));
        assert!(result.contains("tests/test_a.py ... [100%]"));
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
        assert!(result.contains("platform darwin -- Python 3.11.0"));
        assert!(result.len() < output.len());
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
        let output = "=== 5 passed, 2 warnings in 65.12s (0:01:05) ===";
        assert_eq!(filter_pytest_output(output), output);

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
