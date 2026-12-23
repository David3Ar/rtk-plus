//! rtk-plus: `python -m unittest` under the test-run rule.
//!
//! unittest reports on stderr: progress characters (one line per test with
//! `-v`), a block per failure, and `Ran N tests` with the outcome. Green is
//! that outcome in one line; red adds each failure block with its title,
//! traceback and message. The tests' own console output (prints, log
//! records) is dropped; the raw run stays reachable via `rtk recall`. Output
//! without unittest's summary (a usage error, a crash) stays whole.
//!
//! The typed interpreter runs as written (`rtk run --filter unittest --
//! .venv/bin/python -m unittest ...`), so a venv keeps its own Python.

use crate::core::arg_tokenizer::{Dialect, Flag, Grammar, TokenKind, ValueSpec, tokenize_grammar};
use crate::core::runner;
use crate::core::shell::display_args;
use crate::core::utils::strip_ansi;
use anyhow::Result;
use regex::Regex;
use std::process::Command;
use std::sync::LazyLock;

const VERBOSE: Flag = Flag::pair("v", "verbose");
const QUIET: Flag = Flag::pair("q", "quiet");
const HELP: Flag = Flag::pair("h", "help");
/// Adds a "Slowest test durations" report, which the summary would drop.
const DURATIONS: Flag = Flag::long("durations").takes(ValueSpec::value());
/// `python -m unittest -h` and `python -m unittest discover -h`, Python 3.9–3.15.
const UNITTEST_FLAGS: &[Flag] = &[
    VERBOSE,
    QUIET,
    HELP,
    DURATIONS,
    Flag::long("locals"),
    Flag::pair("f", "failfast"),
    Flag::pair("c", "catch"),
    Flag::pair("b", "buffer"),
    Flag::short("k").takes(ValueSpec::value()),
    Flag::pair("s", "start-directory").takes(ValueSpec::value()),
    Flag::pair("p", "pattern").takes(ValueSpec::value()),
    Flag::pair("t", "top-level-directory").takes(ValueSpec::value()),
];
const UNITTEST_GRAMMAR: Grammar = Grammar::new(Dialect::Posix, &[UNITTEST_FLAGS]);

/// unittest's separators: `=` opens a failure block, `-` closes its title and
/// precedes the summary.
const EQUALS: &str = "======================================================================";
const DASHES: &str = "----------------------------------------------------------------------";

static SUMMARY: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^Ran (\d+) (tests?) in (\d+(?:\.\d+)?)s$").expect("valid summary regex")
});
static OUTCOME: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(?:OK|FAILED|NO TESTS RAN)(?: \(.+\))?$").expect("valid outcome regex")
});
static BLOCK_TITLE: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(?:FAIL|ERROR|UNEXPECTED SUCCESS): ").expect("valid block title regex")
});
/// A `-v` result that no failure block repeats.
static KEPT_RESULT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r" \.\.\. (?:ok|skipped .*|expected failure|unexpected success)$")
        .expect("valid result regex")
});
/// A `-v` test name on a line of its own, before its docstring line.
static NAME_LINE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^\s*\S+ \([\w.]+\)(?: \(.*\))?$").expect("valid name regex"));
/// A traceback frame in the standard library's unittest package.
static UNITTEST_FRAME: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r#"(?i)^  File "[^"]*[/\\]lib[/\\](?:python\d+(?:\.\d+)*[/\\])?unittest[/\\][^/\\"]+\.py""#,
    )
    .expect("valid frame regex")
});

/// Whether the arguments after `-m unittest` are a reviewed run: declared
/// options only, and none that asks for help or adds the durations report.
pub fn eligible(args: &[String]) -> bool {
    let tokens = tokenize_grammar(args, &UNITTEST_GRAMMAR);
    tokens.iter().all(|token| match token.kind {
        TokenKind::Short | TokenKind::Long => {
            token.flag().is_some() && !token.is_one_of(&[HELP, DURATIONS])
        }
        TokenKind::Positional | TokenKind::DashDash => true,
    })
}

/// Whether the run lists every test (`-v`, unless a later `-q` overrides it).
fn verbose(args: &[String]) -> bool {
    let tokens = tokenize_grammar(args, &UNITTEST_GRAMMAR);
    tokens
        .iter()
        .rev()
        .find(|token| token.is(&VERBOSE) || token.is(&QUIET))
        .is_some_and(|token| token.is(&VERBOSE))
}

/// Where the unittest arguments start in `argv`: after the interpreter and a
/// typed `-m unittest`.
fn user_args_start(argv: &[String]) -> usize {
    let typed_module = argv.get(1).map(String::as_str) == Some("-m")
        && argv.get(2).map(String::as_str) == Some("unittest");
    (if typed_module { 3 } else { 1 }).min(argv.len())
}

/// Run `cmd`, prepared from `argv` (interpreter first), once; filtered and
/// tracked as `unittest`.
pub fn run_original(cmd: Command, argv: &[String]) -> Result<i32> {
    let args = &argv[user_args_start(argv)..];
    let verbose = verbose(args);
    runner::run_filtered(
        cmd,
        "unittest",
        &display_args(args),
        move |raw| filter_unittest(raw, verbose).unwrap_or_else(|| raw.to_string()),
        runner::RunOptions::with_tee("unittest").inherit_stdin(),
    )
}

/// The summary of a unittest run, or `None` when `raw` holds no unittest
/// report to summarise.
pub fn filter_unittest(raw: &str, verbose: bool) -> Option<String> {
    let clean = strip_ansi(raw);
    let lines: Vec<&str> = clean.lines().collect();
    let ran_at = lines.iter().rposition(|line| SUMMARY.is_match(line))?;
    let outcome = lines[ran_at + 1..]
        .iter()
        .find(|line| !line.trim().is_empty())
        .filter(|line| OUTCOME.is_match(line))?;
    let report = ran_at
        .checked_sub(1)
        .filter(|&separator| lines[separator] == DASHES)
        .map(|separator| &lines[..separator])?;
    let blocks = failure_blocks(report);
    if outcome.starts_with("FAILED") && blocks.is_empty() {
        return None;
    }
    let mut parts: Vec<String> = Vec::new();
    if verbose {
        let listed = verbose_lines(report);
        if !listed.is_empty() {
            parts.push(listed.join("\n"));
        }
    }
    parts.extend(blocks.iter().map(|block| block.join("\n")));
    parts.push(summary_line(lines[ran_at], outcome));
    let separator = if blocks.is_empty() { "\n" } else { "\n\n" };
    Some(parts.join(separator) + "\n")
}

/// `Ran 6 tests, FAILED (failures=2)`: the run time only when it is notable.
fn summary_line(ran: &str, outcome: &str) -> String {
    let Some(caps) = SUMMARY.captures(ran) else {
        return format!("{ran}, {outcome}");
    };
    let seconds = &caps[3];
    let timing = if seconds.parse::<f64>().is_ok_and(|s| s >= 1.0) {
        format!(" in {seconds}s")
    } else {
        String::new()
    };
    format!("Ran {} {}{timing}, {outcome}", &caps[1], &caps[2])
}

/// Each failure block: its title (and docstring) and the traceback, without
/// the separators and the frames of the unittest package itself.
fn failure_blocks<'a>(report: &[&'a str]) -> Vec<Vec<&'a str>> {
    let mut blocks: Vec<Vec<&'a str>> = Vec::new();
    let mut current: Option<Vec<&'a str>> = None;
    let mut skipping_frame = false;
    for (index, line) in report.iter().enumerate() {
        let opens_block = *line == EQUALS
            && report
                .get(index + 1)
                .is_some_and(|next| BLOCK_TITLE.is_match(next));
        if opens_block {
            blocks.extend(current.take());
            current = Some(Vec::new());
            skipping_frame = false;
            continue;
        }
        let Some(block) = current.as_mut() else {
            continue;
        };
        if line.starts_with("  File \"") {
            skipping_frame = UNITTEST_FRAME.is_match(line);
        } else if !(skipping_frame && line.starts_with("    ")) {
            skipping_frame = false;
        }
        if !skipping_frame && *line != DASHES {
            block.push(line);
        }
    }
    blocks.extend(current);
    for block in &mut blocks {
        while block.last().is_some_and(|line| line.trim().is_empty()) {
            block.pop();
        }
    }
    blocks.retain(|block| !block.is_empty());
    blocks
}

/// The `-v` lines of tests that no failure block names, each with its name
/// line when a docstring moved the result to the next line.
fn verbose_lines<'a>(report: &[&'a str]) -> Vec<&'a str> {
    let mut kept = Vec::new();
    for (index, line) in report.iter().enumerate() {
        if *line == EQUALS {
            break;
        }
        if !KEPT_RESULT.is_match(line) {
            continue;
        }
        if let Some(name) = index.checked_sub(1).map(|previous| report[previous])
            && NAME_LINE.is_match(name)
            && !NAME_LINE.is_match(line.split(" ... ").next().unwrap_or(line))
        {
            kept.push(name);
        }
        kept.push(line);
    }
    kept
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::arg_tokenizer::assert_takes_value_table;

    fn count_tokens(text: &str) -> usize {
        text.split_whitespace().count()
    }

    fn args(line: &str) -> Vec<String> {
        line.split_whitespace().map(String::from).collect()
    }

    #[test]
    fn grammar_matches_its_table() {
        assert_takes_value_table(
            &UNITTEST_GRAMMAR,
            &[
                (TokenKind::Short, &["v", "q", "h", "f", "c", "b"], None),
                (
                    TokenKind::Long,
                    &[
                        "verbose", "quiet", "help", "locals", "failfast", "catch", "buffer",
                    ],
                    None,
                ),
                (
                    TokenKind::Short,
                    &["k", "s", "p", "t"],
                    Some(ValueSpec::value()),
                ),
                (
                    TokenKind::Long,
                    &[
                        "durations",
                        "start-directory",
                        "pattern",
                        "top-level-directory",
                    ],
                    Some(ValueSpec::value()),
                ),
            ],
        );
    }

    #[test]
    fn reviewed_arguments_are_eligible() {
        for line in [
            "",
            "tests.test_x",
            "-v tests/test_x.py",
            "discover -s tests -p test_*.py -t .",
            "-vbf -k smoke",
            "-k -v",
            "--locals -q",
        ] {
            assert!(eligible(&args(line)), "{line}");
        }
        for line in ["-h", "--help", "--durations 5", "-x", "--verb", "-vh"] {
            assert!(!eligible(&args(line)), "{line}");
        }
    }

    #[test]
    fn verbosity_follows_the_last_flag() {
        assert!(verbose(&args("-v tests")));
        assert!(verbose(&args("--verbose")));
        assert!(!verbose(&args("-v -q")));
        assert!(!verbose(&args("-k -v")));
        assert!(!verbose(&args("tests")));
    }

    #[test]
    fn green_run_is_one_line() {
        let raw = include_str!("../../../tests/fixtures/unittest_green_raw.txt");
        assert_eq!(
            filter_unittest(raw, false).as_deref(),
            Some("Ran 4 tests, OK (skipped=1)\n")
        );
    }

    #[test]
    fn green_verbose_run_lists_each_test() {
        let raw = include_str!("../../../tests/fixtures/unittest_green_v_raw.txt");
        assert_eq!(
            filter_unittest(raw, true).as_deref(),
            Some(
                "test_add (tests.test_green.GreenTests.test_add) ... ok\n\
                 test_items (tests.test_green.GreenTests.test_items) ... ok\n\
                 test_network (tests.test_green.GreenTests.test_network) ... skipped 'needs network'\n\
                 test_upper (tests.test_green.GreenTests.test_upper) ... ok\n\
                 Ran 4 tests, OK (skipped=1)\n"
            )
        );
    }

    #[test]
    fn red_run_keeps_each_failure_block() {
        let raw = include_str!("../../../tests/fixtures/unittest_red_raw.txt");
        let expected = r#"ERROR: test_parse (tests.test_red.RedTests.test_parse)
Traceback (most recent call last):
  File "/work/proj/tests/test_red.py", line 16, in test_parse
    int("x")
    ~~~^^^^^
ValueError: invalid literal for int() with base 10: 'x'

ERROR: test_broken (unittest.loader._FailedTest.test_broken)
ImportError: Failed to import test module: test_broken
Traceback (most recent call last):
  File "/work/proj/tests/test_broken.py", line 1, in <module>
    import missing_module_for_rtk_fixture  # noqa: F401
    ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
ModuleNotFoundError: No module named 'missing_module_for_rtk_fixture'

FAIL: test_total (tests.test_red.RedTests.test_total)
Totals add up.
Traceback (most recent call last):
  File "/work/proj/tests/test_red.py", line 13, in test_total
    self.assertEqual(total([1, 2]), 3)
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^^^^^^^^
AssertionError: 4 != 3

FAIL: test_values (tests.test_red.RedTests.test_values) (name='b')
Traceback (most recent call last):
  File "/work/proj/tests/test_red.py", line 25, in test_values
    self.assertEqual(name, "a")
    ~~~~~~~~~~~~~~~~^^^^^^^^^^^
AssertionError: 'b' != 'a'
- b
+ a

Ran 6 tests, FAILED (failures=2, errors=2, expected failures=1)
"#;
        assert_eq!(filter_unittest(raw, false).as_deref(), Some(expected));
    }

    #[test]
    fn red_run_drops_console_output_and_saves() {
        for fixture in [
            include_str!("../../../tests/fixtures/unittest_red_raw.txt"),
            include_str!("../../../tests/fixtures/unittest_red_py39_raw.txt"),
        ] {
            let out = filter_unittest(fixture, false).expect("summary");
            assert!(!out.contains("UNITTEST_CONSOLE_MARKER"), "{out}");
            assert!(!out.contains("WARNING:root"), "{out}");
            assert!(!out.contains("loader.py"), "{out}");
            for marker in [
                "ERROR: test_parse",
                "test_red.py\", line 16",
                "ValueError: invalid literal",
                "ModuleNotFoundError: No module named",
                "FAIL: test_total",
                "Totals add up.",
                "AssertionError: 4 != 3",
                "(name='b')",
                "Ran 6 tests, FAILED (failures=2, errors=2, expected failures=1)",
            ] {
                assert!(out.contains(marker), "{marker}: {out}");
            }
        }
    }

    #[test]
    fn red_run_with_log_records_saves() {
        let raw = include_str!("../../../tests/fixtures/unittest_red_logs_raw.txt");
        let out = filter_unittest(raw, false).expect("summary");
        for marker in [
            "FAIL: test_service_17",
            "test_service.py\", line 22",
            "AssertionError: 17 == 17 : service 17 restarted twice",
            "FAIL: test_service_23",
            "AssertionError: 23 == 23",
            "Ran 40 tests, FAILED (failures=2)",
        ] {
            assert!(out.contains(marker), "{marker}: {out}");
        }
        assert!(!out.contains("Keeping protected image"), "{out}");
        assert!(!out.contains("container.start"), "{out}");
        let savings = 100.0 - (count_tokens(&out) as f64 / count_tokens(raw) as f64 * 100.0);
        assert!(savings >= 20.0, "expected >=20% savings, got {savings:.1}%");
    }

    #[test]
    fn red_verbose_run_lists_tests_without_repeating_failures() {
        let raw = include_str!("../../../tests/fixtures/unittest_red_v_raw.txt");
        let out = filter_unittest(raw, true).expect("summary");
        assert!(out.starts_with(
            "test_known (tests.test_red.RedTests.test_known) ... expected failure\n\
             test_ok (tests.test_red.RedTests.test_ok) ... ok\n\nERROR: test_parse"
        ));
        assert!(!out.contains("... FAIL"), "{out}");
        assert!(!out.contains("... ERROR"), "{out}");
        assert!(out.ends_with("Ran 5 tests, FAILED (failures=2, errors=1, expected failures=1)\n"));
    }

    #[test]
    fn docstring_result_keeps_its_name_line() {
        let raw = "test_a (m.T.test_a)\nAdds up. ... ok\n\n----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nOK\n";
        assert_eq!(
            filter_unittest(raw, true).as_deref(),
            Some("test_a (m.T.test_a)\nAdds up. ... ok\nRan 1 test, OK\n")
        );
    }

    #[test]
    fn no_tests_and_notable_time_are_reported() {
        let raw = include_str!("../../../tests/fixtures/unittest_none_raw.txt");
        assert_eq!(
            filter_unittest(raw, false).as_deref(),
            Some("Ran 0 tests, NO TESTS RAN\n")
        );
        let slow = "..\n----------------------------------------------------------------------\nRan 2 tests in 12.034s\n\nOK\n";
        assert_eq!(
            filter_unittest(slow, false).as_deref(),
            Some("Ran 2 tests in 12.034s, OK\n")
        );
    }

    #[test]
    fn frames_in_a_project_directory_named_unittest_stay() {
        let raw = "F\n======================================================================\nFAIL: test_a (m.T.test_a)\n----------------------------------------------------------------------\nTraceback (most recent call last):\n  File \"/work/unittest/test_m.py\", line 3, in test_a\n    self.fail()\nAssertionError: None\n\n----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nFAILED (failures=1)\n";
        let out = filter_unittest(raw, false).expect("summary");
        assert!(out.contains("/work/unittest/test_m.py\", line 3"), "{out}");
        assert!(out.contains("    self.fail()"), "{out}");
    }

    #[test]
    fn output_without_a_report_stays_whole() {
        for raw in [
            "",
            "usage: python -m unittest [-h] [-v]\npython -m unittest: error: unrecognized arguments: -x\n",
            "..\nSegmentation fault\n",
            "Ran 2 tests in 0.1s\n\nOK\n",
            // FAILED without a block it could show.
            "----------------------------------------------------------------------\nRan 1 test in 0.000s\n\nFAILED (failures=1)\n",
        ] {
            assert_eq!(filter_unittest(raw, false), None, "{raw}");
        }
    }

    #[test]
    fn colored_report_is_read_without_escapes() {
        let raw = "\x1b[32m.\x1b[0m\n----------------------------------------------------------------------\nRan 1 test in 0.000s\n\n\x1b[1;32mOK\x1b[0m\n";
        assert_eq!(
            filter_unittest(raw, false).as_deref(),
            Some("Ran 1 test, OK\n")
        );
    }
}
