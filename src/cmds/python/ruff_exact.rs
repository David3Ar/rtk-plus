//! rtk-plus: lossless route for finite human `ruff check` / `ruff format --check`.
//!
//! Eligible forms run once and both streams go through the reversible prefix
//! codec (shared `file.py:` locations). Everything else keeps the regular
//! ruff filters.

use crate::core::prefix_codec::run::run_exact;
use crate::core::utils::resolved_command;
use anyhow::Result;
use regex::Regex;
use std::sync::LazyLock;

pub const KIND: &str = "ruff";

static DIAGNOSTIC: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^([^\n]+?\.py:)(\d+:\d+: .*)$").expect("valid regex"));

/// Byte length of the shareable location prefix of a diagnostic line.
pub fn split(line: &str) -> Option<usize> {
    DIAGNOSTIC.captures(line).map(|caps| caps[1].len())
}

/// Whether `args` (starting at the ruff subcommand) is a reviewed human check.
pub fn eligible(args: &[String]) -> bool {
    let Some(subcommand) = args.first().map(String::as_str) else {
        return false;
    };
    let check = match subcommand {
        "check" => true,
        "format" => false,
        _ => return false,
    };
    let rest = &args[1..];
    if !check && !rest.iter().any(|arg| arg == "--check") {
        return false;
    }
    let is_flag = |arg: &str| match arg {
        "--no-cache" => true,
        "--no-fix" => check,
        "--check" => !check,
        _ => false,
    };
    let is_value = |key: &str| match key {
        "--exclude" | "--extend-exclude" | "--target-version" => true,
        "--select" | "--extend-select" | "--ignore" | "--extend-ignore" | "--output-format" => {
            check
        }
        _ => false,
    };
    let mut index = 0;
    while index < rest.len() {
        let arg = rest[index].as_str();
        let (key, value) = match arg.split_once('=') {
            Some((key, value)) => (key, Some(value)),
            None => (arg, None),
        };
        if is_flag(arg) {
        } else if is_value(key) {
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
            if key == "--output-format" && value != "concise" {
                return false;
            }
        } else if arg.starts_with(['-', '@']) {
            return false;
        }
        index += 1;
    }
    true
}

/// Run an eligible command through the codec; `args` is the ruff argv.
pub fn run(args: &[String], display: &str, verbose: u8) -> Result<i32> {
    let mut cmd = resolved_command("ruff");
    cmd.args(args);
    if verbose > 0 {
        eprintln!("Running: ruff {display}");
    }
    run_exact(
        cmd,
        &crate::core::shell::with_args("ruff", display),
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
    fn reviewed_human_checks_are_eligible() {
        for list in [
            &["check"][..],
            &["check", "--output-format", "concise", "space name.py"],
            &["check", "--no-fix", "--select=F401", "."],
            &["format", "--check", "bad.py"],
            &["format", "--check", "--no-cache", "."],
        ] {
            assert!(eligible(&args(list)), "{list:?}");
        }
    }

    #[test]
    fn mutation_machine_and_unknown_modes_are_native() {
        for list in [
            &[][..],
            &["mypy", "."],
            &["format"],
            &["check", "--fix"],
            &["check", "--fix-only"],
            &["check", "--output-format=json"],
            &["check", "--output-format", "full"],
            &["check", "--watch"],
            &["check", "--show-settings"],
            &["check", "--output-file", "out"],
            &["check", "--config", "lint.fixable=['ALL']"],
            &["check", "--select"],
            &["format", "--check", "--diff"],
            &["format", "--check", "--output-format", "concise"],
            &["check", "@args"],
            &["check", "--", "--fix"],
        ] {
            assert!(!eligible(&args(list)), "{list:?}");
        }
    }

    #[test]
    fn matches_legacy_on_recorded_runs() {
        let cases: [(&[u8], &[u8]); 2] = [
            (
                include_bytes!("testdata/ruff-check.native.stdout"),
                include_bytes!("testdata/ruff-check.legacy.stdout"),
            ),
            (
                include_bytes!("testdata/ruff-format-check.native.stdout"),
                include_bytes!("testdata/ruff-format-check.legacy.stdout"),
            ),
        ];
        for (native, legacy) in cases {
            assert_eq!(compact(native, KIND, split), legacy);
            assert_eq!(expand(legacy, KIND), native);
        }
    }

    #[test]
    fn split_matches_legacy_regex_on_corpus() {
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
    fn concise_locations_roundtrip_all_diagnostics_and_unknown_text() {
        let mut raw = String::new();
        for i in 0..40 {
            raw.push_str(&format!(
                "project with spaces/very_long_shared_source_directory/diagnostics.py:{i}:7: F401 distinct message {i}\n"
            ));
        }
        raw.push_str("Found 40 errors.\nUNKNOWN warning\n");
        let packed = compact(raw.as_bytes(), KIND, split);
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, KIND), raw.as_bytes());
        assert!(String::from_utf8_lossy(&packed).contains("Found 40 errors.\nUNKNOWN warning\n"));
        for i in 0..40 {
            assert!(
                String::from_utf8_lossy(&packed)
                    .contains(&format!("{i}:7: F401 distinct message {i}"))
            );
        }
    }

    #[test]
    fn raw_boundaries_and_protected_literals() {
        for raw in [
            &b""[..],
            b"All checks passed!\n",
            b"[]\n",
            b"bad\xff\n",
            b"ansi\x1b[0m\n",
            b"CR\r\n",
            b"binary\0\n",
            b"incomplete",
            b"@0:literal\n",
        ] {
            assert_eq!(compact(raw, KIND, split), raw);
            assert_eq!(expand(raw, KIND), raw);
        }
        let header = crate::core::prefix_codec::header(KIND);
        let literals = [
            [header.as_bytes(), b"@0=\"path:\"\n@0:message\n"].concat(),
            [header.as_bytes(), b"literal output\n"].concat(),
            b"RTK-PREFIX-v1 unknown\nbad\xff\x00".to_vec(),
            b"RTK-CTEST-v1 literal\n".to_vec(),
        ];
        for raw in literals {
            let packed = compact(&raw, KIND, split);
            assert_ne!(packed, raw);
            assert_eq!(expand(&packed, KIND), raw);
        }
    }
}
