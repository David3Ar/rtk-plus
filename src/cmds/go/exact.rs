//! rtk-plus: lossless route for finite human `go build`, `go vet` and `go test -v` runs.
//!
//! Eligible forms run once and both streams go through the reversible prefix
//! codec (shared `file.go:` locations and `Test/` parent names), so no
//! subtest name, outcome or timing is dropped. Everything else keeps the
//! regular go filters.

use crate::core::prefix_codec::run::run_exact;
use crate::core::utils::resolved_command;
use anyhow::Result;
use regex::Regex;
use std::sync::LazyLock;

pub const KIND: &str = "go";

/// `[^\n]+?\.go:` followed by a position `\d+(?::\d+)?: `. The legacy pattern
/// checks the position with a lookahead, which `regex` lacks; here it is part
/// of the second group instead. Which `.go:` the lazy first group stops at is
/// the same, because both need the identical text to follow.
static SOURCE: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^([^\n]+?\.go:)(\d+(?::\d+)?: .*)$").expect("valid regex"));

/// Parent test name of a `=== RUN`, `=== PAUSE`, `=== CONT` or result line.
/// Python `\s` also matches the ASCII separators U+001C..U+001F.
static SUBTEST: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(
        r"^((?:=== (?:RUN|PAUSE|CONT)   |[\s\x1c-\x1f]*--- (?:PASS|FAIL|SKIP): )[^\s\x1c-\x1f/]+/)(.*)$",
    )
    .expect("valid regex")
});

/// Byte length of the shareable prefix of a go output line.
pub fn split(line: &str) -> Option<usize> {
    [&*SOURCE, &*SUBTEST]
        .iter()
        .find_map(|pattern| pattern.captures(line).map(|caps| caps[1].len()))
}

/// Whether `args` (starting at `build|test|vet`) stays inside the reviewed
/// finite human forms.
pub fn eligible(args: &[String]) -> bool {
    let Some(subcommand) = args.first().map(String::as_str) else {
        return false;
    };
    if !matches!(subcommand, "build" | "test" | "vet") {
        return false;
    }
    let mut flags: Vec<&str> = vec!["-race", "-trimpath", "-a"];
    let mut values: Vec<&str> = vec!["-p", "-tags", "-mod"];
    match subcommand {
        "build" => values.push("-o"),
        "test" => {
            flags.extend(["-v", "-short", "-failfast"]);
            values.extend([
                "-run",
                "-skip",
                "-count",
                "-timeout",
                "-parallel",
                "-shuffle",
            ]);
        }
        _ => {}
    }
    let rest = &args[1..];
    // Without `-v`, upstream's JSON summary keeps every failure in fewer bytes
    // (`routes.py` go-test-fail: 506 upstream vs 589 lossless).
    if subcommand == "test" && !rest.iter().any(|arg| arg == "-v") {
        return false;
    }
    let mut index = 0;
    while index < rest.len() {
        let arg = rest[index].as_str();
        let (option, value) = match arg.split_once('=') {
            Some((option, value)) => (option, Some(value)),
            None => (arg, None),
        };
        if flags.contains(&arg) {
        } else if values.contains(&option) {
            let value = match value {
                Some(value) => value,
                None => {
                    index += 1;
                    match rest.get(index) {
                        Some(value) => value,
                        None => return false,
                    }
                }
            };
            if value.is_empty() || value.starts_with(['-', '@']) {
                return false;
            }
        } else if arg.starts_with(['-', '@']) || arg.contains('=') {
            return false;
        }
        // Anything else is a package or file selector, passed literally to Go.
        index += 1;
    }
    true
}

/// Run an eligible command through the codec; `args` is the go argv.
pub fn run(args: &[String], display: &str, verbose: u8) -> Result<i32> {
    let mut cmd = resolved_command("go");
    cmd.args(args);
    if verbose > 0 {
        eprintln!("Running: go {display}");
    }
    run_exact(
        cmd,
        &crate::core::shell::with_args("go", display),
        KIND,
        split,
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::prefix_codec::{compact, expand};

    fn args(list: &[&str]) -> Vec<String> {
        list.iter().map(|s| s.to_string()).collect()
    }

    #[test]
    fn finite_human_forms_are_eligible() {
        for list in [
            &["build", "./..."][..],
            &["test", "-v", "-count=1", "./..."],
            &["vet", "./..."],
            &["build"],
            &["test", "-v", "-run", "TestX", "pkg/a"],
        ] {
            assert!(eligible(&args(list)), "{list:?}");
        }
    }

    #[test]
    fn exact_and_unknown_forms_stay_native() {
        for list in [
            &[][..],
            &["test", "./..."],
            &["test", "-run", "TestX", "pkg/a"],
            &["test", "-json", "./..."],
            &["test", "-args", "-json"],
            &["build", "-o", "-", "./..."],
            &["test", "-future-flag"],
            &["fmt", "./..."],
            &["test", "-run"],
            &["test", "-coverprofile=coverage.out"],
            &["vet", "-v"],
            &["build", "@flags"],
            &["build", "GOOS=linux"],
            &["test", "-h"],
        ] {
            assert!(!eligible(&args(list)), "{list:?}");
        }
    }

    #[test]
    fn matches_legacy_on_recorded_runs() {
        let cases: [(&[u8], &[u8]); 3] = [
            (
                include_bytes!("testdata/go-vet.native.stderr"),
                include_bytes!("testdata/go-vet.legacy.stderr"),
            ),
            (
                include_bytes!("testdata/go-build-error.native.stderr"),
                include_bytes!("testdata/go-build-error.legacy.stderr"),
            ),
            (
                include_bytes!("testdata/go-test-v.native.stdout"),
                include_bytes!("testdata/go-test-v.legacy.stdout"),
            ),
        ];
        for (native, legacy) in cases {
            assert_eq!(compact(native, KIND, split), legacy);
            assert_eq!(expand(legacy, KIND), native);
        }
    }

    /// The lookahead pattern of the legacy codec is split in two regexes; this
    /// corpus was classified by the legacy Python pattern.
    #[test]
    fn split_matches_legacy_lookahead_pattern_on_corpus() {
        let corpus = include_str!("testdata/split_corpus.jsonl");
        let mut matched = 0;
        for row in corpus.lines() {
            let (want, line): (i64, String) = serde_json::from_str(row).unwrap();
            let got = split(&line).map_or(-1, |at| at as i64);
            assert_eq!(got, want, "{line:?}");
            matched += usize::from(want >= 0);
        }
        assert!(matched > 1000);
    }

    #[test]
    fn nested_tests_preserve_all_names_outcomes_and_timings() {
        let parent = "TestRepeatedLongParentSuiteNameForExactPrefixSharingEvidence";
        let mut raw = String::new();
        for i in 0..60 {
            let outcome = ["PASS", "FAIL", "SKIP"][i % 3];
            raw.push_str(&format!("=== RUN   {parent}/case_{i}\n"));
            raw.push_str(&format!("    --- {outcome}: {parent}/case_{i} (0.01s)\n"));
        }
        raw.push_str("GO_ASSERTION_MARKER\nGO_SKIP_REASON\nFAIL\n");
        let packed = compact(raw.as_bytes(), KIND, split);
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, KIND), raw.as_bytes());
        assert!(String::from_utf8_lossy(&packed).contains("case_59 (0.01s)"));
    }

    #[test]
    fn diagnostics_roundtrip_and_raw_boundaries() {
        let mut raw = String::from("unrecognized header\n");
        for i in 0..40 {
            raw.push_str(&format!(
                "/very long/project directory/long_source_directory/diagnostics.go:{i}:3: warning: marker_{i}\n    | source excerpt {i}\n"
            ));
        }
        let packed = compact(raw.as_bytes(), KIND, split);
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, KIND), raw.as_bytes());
        for special in [
            &b"@0:literal\n"[..],
            b"\xff\n",
            b"\x1b[0m\n",
            b"\r\n",
            b"no newline",
        ] {
            let mut tainted = raw.clone().into_bytes();
            tainted.extend_from_slice(special);
            assert_eq!(compact(&tainted, KIND, split), tainted);
        }
        for unknown in [&b""[..], b"unrecognized\n", b"{\"Action\":\"run\"}\n"] {
            assert_eq!(compact(unknown, KIND, split), unknown);
        }
    }
}
