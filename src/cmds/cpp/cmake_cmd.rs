//! `cmake` and `ctest`. A cmake run (configure or `--build`) uses the compiler
//! diagnostics codec; `ctest` shares the name a `Start` line announces with the
//! result line that follows it.
//!
//! ```text
//! RTK-CTEST-v1 (Start @next = the following result's complete test name)
//!     Start 1: @next
//! 1/40 Test #1: some_test_name .... Passed 0.01 sec
//! ```

use regex::Regex;
use std::sync::LazyLock;

use super::basename;
use crate::core::prefix_codec;

pub const TOOLS: [&str; 2] = ["cmake", "ctest"];

const HEADER: &str = "RTK-CTEST-v1 (Start @next = the following result's complete test name)\n";

static START: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^( *Start +(\d+): )(.+)$").expect("invalid ctest start regex"));
static RESULT: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^ *\d+/\d+ Test +# *(\d+): (.+?) \.{2,}.*$").expect("invalid ctest result regex")
});
static OPTION_WITH_TAIL: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"^-(?:T|S|D).+").expect("invalid ctest option regex"));

/// `argv` starts with `cmake` or `ctest`. Informational, scripting, install and
/// dashboard modes stay native.
pub fn eligible(argv: &[String]) -> bool {
    let Some(tool) = argv.first().map(|p| basename(p)) else {
        return false;
    };
    let rest = &argv[1..];
    match tool {
        "cmake" => {
            const NATIVE: [&str; 14] = [
                "--help",
                "--version",
                "--trace",
                "--debug",
                "--graphviz",
                "--install",
                "--open",
                "--find-package",
                "--workflow",
                "--list-presets",
                "-L",
                "-P",
                "-E",
                "-N",
            ];
            !rest.is_empty()
                && !rest.iter().any(|arg| {
                    ["-E", "-P", "-N", "--"].contains(&arg.as_str())
                        || NATIVE.iter().any(|prefix| arg.starts_with(prefix))
                })
        }
        "ctest" => {
            const NATIVE: [&str; 9] = [
                "--help",
                "--version",
                "--show-only",
                "--output-junit",
                "--dashboard",
                "--script",
                "--build-and-test",
                "--test-action",
                "--list-presets",
            ];
            !rest.iter().any(|arg| {
                ["-N", "-T", "-S", "-SP", "-D"].contains(&arg.as_str())
                    || NATIVE.iter().any(|prefix| arg.starts_with(prefix))
                    || OPTION_WITH_TAIL.is_match(arg)
            })
        }
        _ => false,
    }
}

/// Encode `ctest` output.
pub fn compact_ctest(raw: &[u8]) -> Vec<u8> {
    if let Some(protected) = prefix_codec::protect(raw, "ctest") {
        return protected;
    }
    let Some(lines) = prefix_codec::text_lines(raw) else {
        return raw.to_vec();
    };
    // A literal reference must not be confused with the ones introduced below.
    if lines
        .iter()
        .any(|line| START.captures(line).is_some_and(|caps| &caps[3] == "@next"))
    {
        return raw.to_vec();
    }
    let mut output: Vec<String> = lines.iter().map(|line| line.to_string()).collect();
    for index in 0..lines.len().saturating_sub(1) {
        let (Some(start), Some(result)) = (
            START.captures(lines[index]),
            RESULT.captures(lines[index + 1]),
        ) else {
            continue;
        };
        if start[2] == result[1] && start[3] == result[2] {
            output[index] = format!("{}@next", &start[1]);
        }
    }
    let mut packed = HEADER.to_string();
    for line in &output {
        packed.push_str(line);
        packed.push('\n');
    }
    let packed = packed.into_bytes();
    if prefix_codec::worth_it(packed.len(), raw.len()) {
        packed
    } else {
        raw.to_vec()
    }
}

#[cfg(test)]
mod tests {
    use super::super::testutil::{args, golden};
    use super::*;

    fn eligible_line(line: &str) -> bool {
        eligible(&args(&line.split(' ').collect::<Vec<_>>()))
    }

    /// Inverse of [`compact_ctest`], for round-trip checks.
    fn expand(raw: &[u8]) -> Vec<u8> {
        let Some(body) = raw.strip_prefix(HEADER.as_bytes()) else {
            return raw.to_vec();
        };
        let mut lines: Vec<String> = prefix_codec::text_lines(body)
            .expect("text")
            .into_iter()
            .map(String::from)
            .collect();
        for index in 0..lines.len().saturating_sub(1) {
            let Some(start) = START.captures(&lines[index]).filter(|c| &c[3] == "@next") else {
                continue;
            };
            let result = RESULT.captures(&lines[index + 1]).expect("result line");
            assert_eq!(start[2], result[1]);
            lines[index] = format!("{}{}", &start[1], &result[2]);
        }
        lines
            .iter()
            .map(|l| format!("{l}\n"))
            .collect::<String>()
            .into_bytes()
    }

    fn passed_tests(count: usize, name: &str) -> String {
        (1..=count)
            .map(|i| {
                format!(
                    "    Start {i}: {name}_{i}\n{i}/{count} Test #{i}: {name}_{i} .... Passed 0.01 sec\n"
                )
            })
            .collect()
    }

    #[test]
    fn reviewed_commands_are_eligible() {
        for line in [
            "cmake -S . -B build",
            "cmake .",
            "cmake --build build -j 2",
            "/opt/homebrew/bin/cmake --build build --target app",
            "ctest --test-dir build --output-on-failure",
            "ctest -V -R sample",
            "/opt/homebrew/bin/ctest --parallel 2",
            "ctest",
        ] {
            assert!(eligible_line(line), "{line}");
        }
    }

    #[test]
    fn native_interfaces_stay_native() {
        for line in [
            "cmake -E echo hi",
            "cmake -P script.cmake",
            "cmake -Pscript.cmake",
            "cmake --version",
            "cmake --help",
            "cmake --build build -- -j2",
            "cmake -LAH build",
            "cmake -S . -B build --trace-format=json-v1",
            "cmake --install build",
            "cmake",
            "ctest --show-only=json-v1",
            "ctest -N",
            "ctest --output-junit=x.xml",
            "ctest -T Test",
            "ctest -D Experimental",
            "ctest -DExperimental",
            "ctest -S dashboard.cmake",
            "ctest --list-presets",
            "ctest --build-and-test . build",
        ] {
            assert!(!eligible_line(line), "{line}");
        }
    }

    #[test]
    fn ctest_reserved_native_output_is_protected() {
        let payloads: [&[u8]; 4] = [
            b"RTK-CTEST-v1 (Start @next = the following result's complete test name)\nliteral unfiltered output\n",
            b"RTK-CTEST-v1 (Start @next = the following result's complete test name)\nbinary\xff\x00",
            b"RTK-PREFIX-v1 go (expand @N: at line start; other lines unchanged)\n@0=\"native:\"\n@0:literal\n",
            b"RTK-PREFIX-v1 rust (expand @N: at line start; other lines unchanged)\ntail without newline",
        ];
        for raw in payloads {
            let packed = compact_ctest(raw);
            assert_ne!(packed, raw);
            assert!(packed.ends_with(raw));
            assert_eq!(prefix_codec::expand(&packed, "ctest"), raw);
            let nested = compact_ctest(&packed);
            assert_eq!(prefix_codec::expand(&nested, "ctest"), packed);
        }
    }

    #[test]
    fn ctest_dictionary_snapshot_and_nested_encoding() {
        let raw: String = (1..=40)
            .map(|i| {
                let name = format!("very_long_descriptive_test_identity_for_snapshot_{i}");
                format!("    Start {i}: {name}\n{i}/40 Test #{i}: {name} .... Passed 0.01 sec\n")
            })
            .collect();
        let expected: String = (1..=40)
            .map(|i| {
                let name = format!("very_long_descriptive_test_identity_for_snapshot_{i}");
                format!("    Start {i}: @next\n{i}/40 Test #{i}: {name} .... Passed 0.01 sec\n")
            })
            .collect();
        let expected = format!("{HEADER}{expected}");
        assert_eq!(compact_ctest(raw.as_bytes()), expected.as_bytes());
        assert_eq!(expand(expected.as_bytes()), raw.as_bytes());
        let nested = compact_ctest(expected.as_bytes());
        assert!(nested.ends_with(expected.as_bytes()));
        assert_eq!(prefix_codec::expand(&nested, "ctest"), expected.as_bytes());
    }

    #[test]
    fn ctest_every_byte_and_result_is_retained() {
        let mut raw = String::from("Test project /project with spaces/build\n");
        for (i, outcome) in ["Passed", "***Failed", "***Skipped", "***Not Run (Disabled)"]
            .iter()
            .cycle()
            .take(40)
            .enumerate()
        {
            let i = i + 1;
            raw.push_str(&format!(
                "      Start {i:2}: descriptive_test_name_with_shared_long_identity_{i}\n\
                 {i:2}/40 Test #{i:2}: descriptive_test_name_with_shared_long_identity_{i} ........... {outcome}  0.01 sec\n"
            ));
        }
        raw.push_str(
            "ASSERT marker\nstack.cpp:4\nSKIP_REASON marker\n50% tests passed, 20 tests failed out of 40\nTotal Test time = 0.40 sec\n",
        );
        let packed = compact_ctest(raw.as_bytes());
        assert!(packed.len() < raw.len());
        assert_eq!(expand(&packed), raw.as_bytes());
        let text = String::from_utf8(packed).unwrap();
        for marker in [
            "ASSERT marker",
            "SKIP_REASON marker",
            "40/40",
            "Disabled",
            "0.40 sec",
        ] {
            assert!(text.contains(marker), "{marker}");
        }
    }

    #[test]
    fn ctest_unknown_interleaved_and_special_output_stays_raw() {
        let cases: [&[u8]; 8] = [
            b"unknown reporter\n",
            b"    Start 1: same\ncustom output\n1/1 Test #1: same .... Passed\n",
            b"    Start 1: other\n1/1 Test #1: same .... Passed\n",
            b"\xff\n",
            b"a\r\n",
            b"tail",
            b"\x1b[0m\n",
            b"\x00\n",
        ];
        for raw in cases {
            assert_eq!(compact_ctest(raw), raw);
        }
    }

    #[test]
    fn parallel_results_and_unicode_names_roundtrip() {
        let mut raw = String::from(
            "    Start 1: first\n    Start 2: second\n\
             1/2 Test #2: second .... Passed 0.00 sec\n\
             2/2 Test #1: first .... Passed 0.00 sec\n",
        );
        for i in 3..=40 {
            let name = format!("long_unicode_test_name_with spaces_\u{85}\u{2028}_{i}");
            raw.push_str(&format!(
                "    Start {i}: {name}\n{i}/40 Test #{i}: {name} .... Passed 0.00 sec\n"
            ));
        }
        let packed = compact_ctest(raw.as_bytes());
        assert_ne!(packed, raw.as_bytes());
        assert_eq!(expand(&packed), raw.as_bytes());
        let text = String::from_utf8(packed).unwrap();
        assert!(text.contains("Start 1: first"));
        assert!(text.contains("2/2 Test #1: first .... Passed 0.00 sec"));
        let collision = format!("{raw}    Start 41: @next\n41/41 Test #41: literal .... Passed\n");
        assert_eq!(compact_ctest(collision.as_bytes()), collision.as_bytes());
    }

    #[test]
    fn passing_suite_is_smaller_than_native() {
        let raw = passed_tests(40, "integration_suite_for_the_long_named_module_case");
        let packed = compact_ctest(raw.as_bytes());
        assert!(packed.len() < raw.len());
    }

    #[test]
    fn matches_legacy_bytes() {
        let native = golden("ctest-pass", "native.stdout");
        let packed = compact_ctest(&native);
        assert_eq!(packed, golden("ctest-pass", "legacy.stdout"));
        assert_eq!(expand(&packed), native);
    }
}
