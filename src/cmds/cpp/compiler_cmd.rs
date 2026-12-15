//! C and C++ compiler diagnostics: `cc|gcc|clang|c++|g++|clang++` (optionally
//! with a version suffix). Diagnostics repeat the file name; the codec shares it.

use regex::Regex;
use std::sync::LazyLock;

use super::basename;
use crate::core::prefix_codec;

const KIND: &str = "cpp";

static COMPILER: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(?:cc|gcc|clang|c\+\+|g\+\+|clang\+\+)(?:-\d+(?:\.\d+)*)?$")
        .expect("invalid compiler regex")
});
static DIAGNOSTIC: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(.+?:)(\d+(?::\d+)?: (?:fatal error|error|warning|note|remark): .*)$")
        .expect("invalid diagnostic regex")
});

pub fn is_compiler(command: &str) -> bool {
    COMPILER.is_match(basename(command))
}

/// Argument prefixes of exact interfaces and hidden response-file arguments.
const NATIVE_PREFIXES: [&str; 15] = [
    "-M",
    "-fdiagnostics-format",
    "-serialize-diagnostics",
    "--serialize-diagnostics",
    "-Xclang",
    "-dump",
    "-print",
    "@",
    "--help",
    "--version",
    "-cc1",
    "--preprocess",
    "--output",
    "-fdiagnostics-parseable-fixits",
    "-fdiagnostics-print-source-range-info",
];

/// `argv` starts with the compiler. Exact interfaces stay native.
pub fn eligible(argv: &[String]) -> bool {
    if !argv.first().is_some_and(|program| is_compiler(program)) {
        return false;
    }
    !argv.iter().enumerate().skip(1).any(|(index, arg)| {
        arg == "-E"
            || arg == "-o-"
            || NATIVE_PREFIXES.iter().any(|prefix| arg.starts_with(prefix))
            || (arg == "-o" && argv.get(index + 1).is_some_and(|next| next == "-"))
    })
}

fn split(line: &str) -> Option<usize> {
    DIAGNOSTIC.captures(line).map(|caps| caps[1].len())
}

/// Encode compiler (or build tool) output; unknown lines are kept verbatim.
pub fn compact(raw: &[u8]) -> Vec<u8> {
    prefix_codec::compact(raw, KIND, split)
}

#[cfg(test)]
mod tests {
    use super::super::testutil::{args, golden};
    use super::*;

    #[test]
    fn compilers_with_version_suffix_and_path() {
        for name in [
            "cc",
            "gcc",
            "clang",
            "c++",
            "g++",
            "clang++",
            "g++-16",
            "clang-17.0.1",
            "/usr/bin/clang++",
        ] {
            assert!(is_compiler(name), "{name}");
        }
        for name in ["gcc-ar", "cpp", "clang-format", "make", "g++-x", ""] {
            assert!(!is_compiler(name), "{name}");
        }
    }

    #[test]
    fn plain_compiles_are_eligible() {
        for line in [
            "clang++ -Wall -Wextra -std=c++20 -c source.cpp",
            "/usr/bin/clang++ -c x.cpp",
            "g++-16 -Wall -c x.cpp",
            "c++ -o out x.cpp",
        ] {
            let argv = args(&line.split(' ').collect::<Vec<_>>());
            assert!(eligible(&argv), "{line}");
        }
    }

    #[test]
    fn exact_interfaces_remain_native() {
        for suffix in [
            "-E x.cpp",
            "-M x.cpp",
            "-MMD x.cpp",
            "-MJ deps.json x.cpp",
            "-fdiagnostics-format=json x.cpp",
            "-fdiagnostics-format=sarif x.cpp",
            "--serialize-diagnostics=x.dia x.cpp",
            "-Xclang -ast-dump x.cpp",
            "--version",
            "-dumpmachine",
            "-print-search-dirs",
            "@flags.rsp",
            "--preprocess x.cpp",
            "-S -o - x.cpp",
            "-S -o- x.cpp",
            "-cc1 -ast-dump=json x.cpp",
            "--output=- x.cpp",
            "-fdiagnostics-parseable-fixits x.cpp",
            "-fdiagnostics-print-source-range-info x.cpp",
        ] {
            let mut argv = args(&["clang++"]);
            argv.extend(suffix.split(' ').map(String::from));
            assert!(!eligible(&argv), "{suffix}");
        }
        assert!(!eligible(&args(&["ld", "x.o"])));
        assert!(!eligible(&[]));
    }

    #[test]
    fn all_diagnostics_roundtrip_with_unknown_lines() {
        for location in ["12:3", "12"] {
            let mut raw = String::from("In file included from dependency.hpp:1:\n");
            for (i, kind) in ["warning", "error", "note", "fatal error"]
                .iter()
                .cycle()
                .take(80)
                .enumerate()
            {
                raw.push_str(&format!(
                    "/long/project directory/src/complicated_template_file.cpp:{location}: \
                     {kind}: diagnostic {i} std::vector<std::string>\n  12 | invalid_call();\n     | ^~~~~~~~~~~~\n"
                ));
            }
            raw.push_str("ld: undefined symbol CPP_LINK_MARKER\n80 diagnostics generated.\n");
            let packed = compact(raw.as_bytes());
            assert!(packed.len() < raw.len());
            assert_eq!(prefix_codec::expand(&packed, KIND), raw.as_bytes());
            let text = String::from_utf8(packed).unwrap();
            assert!(text.contains("diagnostic 79") && text.contains("CPP_LINK_MARKER"));
        }
    }

    #[test]
    fn unknown_and_exact_bytes_pass_through() {
        let repeated = "/long/repeated/path/file.cpp:1:2: warning: hello\n".repeat(40);
        let mut cases: Vec<Vec<u8>> = vec![
            b"".to_vec(),
            b"unknown linker output\n".to_vec(),
            b"x.cpp:1:2: error: x\n".to_vec(),
        ];
        for tail in [
            &b"@0:literal source content\n"[..],
            b"@0=literal source content\n",
            b"\xff\n",
            b"\x1b[0m\n",
            b"\x00\n",
            b"\r\n",
            b"tail",
        ] {
            let mut raw = repeated.clone().into_bytes();
            raw.extend_from_slice(tail);
            cases.push(raw);
        }
        for raw in cases {
            assert_eq!(compact(&raw), raw);
        }
    }

    #[test]
    fn unicode_content_and_multiple_file_dictionaries() {
        let mut raw = String::new();
        for i in 0..50 {
            for name in ["quote\"name", "colon:name"] {
                raw.push_str(&format!(
                    "/project with spaces/long path/{name}.cpp:{i}:3: note: one\u{85}two\u{2028}three\n"
                ));
            }
        }
        let packed = compact(raw.as_bytes());
        assert_ne!(packed, raw.as_bytes());
        assert_eq!(prefix_codec::expand(&packed, KIND), raw.as_bytes());
    }

    #[test]
    fn reserved_native_output_is_protected() {
        let raw = b"RTK-CTEST-v1 looks like ours\nmore\n";
        let packed = compact(raw);
        assert_ne!(packed, raw);
        assert!(packed.ends_with(raw));
    }

    #[test]
    fn matches_legacy_bytes() {
        for (case, stream) in [
            ("cpp-errors", "stderr"),
            ("cpp-warnings", "stderr"),
            ("cpp-linker", "stderr"),
            ("make-warnings", "stderr"),
            ("make-warnings", "stdout"),
            ("ninja-warnings", "stdout"),
            ("cmake-build", "stdout"),
        ] {
            let native = golden(case, &format!("native.{stream}"));
            let packed = compact(&native);
            assert_eq!(
                packed,
                golden(case, &format!("legacy.{stream}")),
                "{case} {stream}"
            );
            assert_eq!(prefix_codec::expand(&packed, KIND), native, "{case}");
        }
    }
}
