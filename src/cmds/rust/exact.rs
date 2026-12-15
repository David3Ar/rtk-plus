//! rtk-plus: lossless route for finite human `cargo build|check|clippy` runs.
//!
//! Eligible forms run once and both streams go through the reversible prefix
//! codec (shared `file.rs:` locations), so nothing is dropped. Everything else
//! keeps the regular cargo filters.

use crate::core::prefix_codec::run::run_exact;
use crate::core::utils::resolved_command;
use anyhow::Result;
use regex::Regex;
use std::ffi::OsString;
use std::sync::LazyLock;

pub const KIND: &str = "rust";

/// Python `\s` also matches the ASCII separators U+001C..U+001F.
static LOCATION: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^((?:[\s\x1c-\x1f]*(?:-->|:::) )?[^\n]+?\.rs:)(\d+(?::\d+)?(?:[: ].*|))$")
        .expect("valid regex")
});

/// Byte length of the shareable location prefix of a diagnostic line.
pub fn split(line: &str) -> Option<usize> {
    LOCATION.captures(line).map(|caps| caps[1].len())
}

const FLAGS: &[&str] = &[
    "--offline",
    "--locked",
    "--frozen",
    "--release",
    "--lib",
    "--bins",
    "--examples",
    "--tests",
    "--benches",
    "--all-targets",
    "--all-features",
    "--no-default-features",
    "--workspace",
    "-q",
    "--quiet",
    "-v",
    "--verbose",
];
const VALUES: &[&str] = &[
    "-p",
    "--package",
    "--features",
    "-F",
    "--target",
    "--target-dir",
    "--manifest-path",
    "--jobs",
    "-j",
    "--profile",
    "--bin",
    "--example",
    "--test",
    "--bench",
    "--exclude",
    "--color",
];

/// Whether the arguments after `cargo build|check|clippy` stay inside the
/// reviewed finite human forms.
pub fn eligible(args: &[String]) -> bool {
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        let (option, value) = match arg.split_once('=') {
            Some((option, value)) => (option, Some(value)),
            None => (arg, None),
        };
        if FLAGS.contains(&arg) {
        } else if VALUES.contains(&option) {
            let value = match value {
                Some(value) => value,
                None => {
                    index += 1;
                    match args.get(index) {
                        Some(value) => value,
                        None => return false,
                    }
                }
            };
            if value.is_empty() || value.starts_with(['-', '@']) {
                return false;
            }
            if option == "--color" && value != "never" {
                return false;
            }
        } else {
            return false;
        }
        index += 1;
    }
    true
}

/// Run an eligible command through the codec; `args` is the full cargo argv.
pub fn run(args: &[OsString], display: &str, verbose: u8) -> Result<i32> {
    let mut cmd = resolved_command("cargo");
    cmd.args(args);
    if verbose > 0 {
        eprintln!("Running: cargo {display}");
    }
    run_exact(
        cmd,
        &crate::core::shell::with_args("cargo", display),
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
            &[][..],
            &["--offline", "--color", "never"],
            &["--all-targets"],
            &["-p", "fixture"],
            &["--features=a,b", "--release", "-j", "4"],
        ] {
            assert!(eligible(&args(list)), "{list:?}");
        }
    }

    #[test]
    fn exact_and_unknown_forms_stay_native() {
        for list in [
            &["--message-format=json"][..],
            &["--future-flag"],
            &["--color", "always"],
            &["--", "-D", "warnings"],
            &["--manifest-path"],
            &["@flags"],
            &["-p", "-x"],
            &["-p="],
            &["positional"],
        ] {
            assert!(!eligible(&args(list)), "{list:?}");
        }
    }

    /// Golden pairs produced by the legacy Python codec.
    #[test]
    fn matches_legacy_on_recorded_runs() {
        let cases: [(&[u8], &[u8]); 3] = [
            (
                include_bytes!("testdata/cargo-check-warnings.native.stderr"),
                include_bytes!("testdata/cargo-check-warnings.legacy.stderr"),
            ),
            (
                include_bytes!("testdata/cargo-clippy.native.stderr"),
                include_bytes!("testdata/cargo-clippy.legacy.stderr"),
            ),
            (
                include_bytes!("testdata/cargo-build-error.native.stderr"),
                include_bytes!("testdata/cargo-build-error.legacy.stderr"),
            ),
        ];
        for (native, legacy) in cases {
            assert_eq!(compact(native, KIND, split), legacy);
            assert_eq!(expand(legacy, KIND), native);
        }
    }

    /// Every line is classified like the legacy `re.fullmatch`, including
    /// non-matches (-1) and Unicode whitespace edge cases.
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
    fn diagnostics_roundtrip_preserves_every_record() {
        let mut raw = String::from("unrecognized header\n");
        for i in 0..40 {
            raw.push_str(&format!(
                "  --> /very long/project directory/long_source_directory/diagnostics.rs:{i}:3: warning: marker_{i}\n    | source excerpt {i}\n    | ^~~~~\n"
            ));
        }
        raw.push_str("tail marker: failed, skipped, 3.15s\n");
        let packed = compact(raw.as_bytes(), KIND, split);
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed, KIND), raw.as_bytes());
        assert!(String::from_utf8_lossy(&packed).contains("marker_39"));
        for special in [
            &b"@0:literal\n"[..],
            b"@0=literal\n",
            b"\xff\n",
            b"\x00\n",
            b"\x1b[0m\n",
            b"\r\n",
            b"missing newline",
        ] {
            let mut tainted = raw.clone().into_bytes();
            tainted.extend_from_slice(special);
            assert_eq!(compact(&tainted, KIND, split), tainted);
        }
        for unknown in [
            &b""[..],
            b"unrecognized\n",
            b"{\"reason\":\"compiler-message\"}\n",
        ] {
            assert_eq!(compact(unknown, KIND, split), unknown);
        }
    }
}
