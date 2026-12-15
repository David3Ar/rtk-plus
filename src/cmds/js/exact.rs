//! rtk-plus: lossless routes for finite `tsc`, `vitest run` and `deno check|test`.
//!
//! An eligible call runs once, keeps its exit code, and passes stdout and
//! stderr through the reversible prefix codec: repeated path prefixes are
//! shared and every other byte is kept, or the raw bytes are returned. Calls
//! outside the finite, human-readable forms keep the upstream filters.

use regex::Regex;
use std::sync::LazyLock;

pub const TYPESCRIPT: &str = "typescript";
pub const VITEST: &str = "vitest";
pub const DENO: &str = "deno";

static TYPESCRIPT_RECORD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(.+?\.[cm]?[jt]sx?)(\(\d+,\d+\): (?:error|warning) TS\d+:.*)$").unwrap()
});

/// End of the shareable prefix of a TypeScript diagnostic: `file.ts` of `file.ts(1,7): error TS...`.
pub fn typescript_split(line: &str) -> Option<usize> {
    TYPESCRIPT_RECORD.captures(line)?.get(1).map(|m| m.end())
}

static VITEST_RECORD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^((?: [✓×↓] | (?:FAIL|PASS)  |(?:stdout|stderr) \| )(?:[^\n]+/)+)([^/\n]+)$")
        .unwrap()
});

/// End of the shared directory prefix of a vitest file or test record.
pub fn vitest_split(line: &str) -> Option<usize> {
    VITEST_RECORD.captures(line)?.get(1).map(|m| m.end())
}

static DENO_RECORD: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^(    at (?:[^\n]+ \()?file://[^\n]+?)(:\d+:\d+\)?.*)$").unwrap()
});

/// End of the shared module path of a deno stack frame.
pub fn deno_split(line: &str) -> Option<usize> {
    DENO_RECORD.captures(line)?.get(1).map(|m| m.end())
}

/// Parse `rest` the way the legacy router did. `booleans` take an optional
/// `true|false`, `values` take one value that is not an option or `@file`,
/// `flags` take none, and anything else must be a plain positional accepted
/// by `positional`.
fn options(
    rest: &[String],
    flags: &[&str],
    values: &[&str],
    booleans: &[&str],
    positional: Option<fn(&str) -> bool>,
) -> bool {
    let is_bool = |s: &str| s == "true" || s == "false";
    let mut index = 0;
    while index < rest.len() {
        let arg = rest[index].as_str();
        let (key, separator, value) = match arg.split_once('=') {
            Some((key, value)) => (key, true, value),
            None => (arg, false, ""),
        };
        if booleans.contains(&key) {
            if separator && !is_bool(value) {
                return false;
            }
            if !separator && rest.get(index + 1).is_some_and(|next| is_bool(next)) {
                index += 1;
            }
        } else if flags.contains(&arg) {
        } else if values.contains(&key) {
            if !separator {
                index += 1;
                match rest.get(index) {
                    Some(next) if !next.starts_with(['-', '@']) => {}
                    _ => return false,
                }
            } else if value.is_empty() || value.starts_with('@') {
                return false;
            }
        } else if arg.starts_with(['-', '@'])
            || arg.is_empty()
            || positional.is_some_and(|accepts| !accepts(arg))
        {
            return false;
        }
        index += 1;
    }
    true
}

fn is_script(arg: &str) -> bool {
    let Some((_, extension)) = arg.rsplit_once('.') else {
        return false;
    };
    let extension = extension.strip_prefix(['c', 'm']).unwrap_or(extension);
    matches!(extension, "ts" | "js" | "tsx" | "jsx")
}

/// Whether `rtk tsc ARGS` is a finite compile whose output the codec may carry.
pub fn tsc_eligible(args: &[String]) -> bool {
    let build = args
        .first()
        .is_some_and(|arg| arg == "--build" || arg == "-b");
    let rest = if build { &args[1..] } else { args };
    const BOOLEANS: &[&str] = &[
        "--pretty",
        "--noEmit",
        "--strict",
        "--skipLibCheck",
        "--incremental",
        "--composite",
        "--declaration",
        "--declarationMap",
        "--sourceMap",
        "--allowJs",
        "--checkJs",
        "--esModuleInterop",
        "--noEmitOnError",
        "--ignoreConfig",
    ];
    const VALUES: &[&str] = &[
        "-p",
        "--project",
        "-t",
        "--target",
        "-m",
        "--module",
        "--moduleResolution",
        "--lib",
        "--types",
        "--outDir",
        "--rootDir",
        "--tsBuildInfoFile",
        "--jsx",
    ];
    let flags: &[&str] = if build {
        &["--force", "-f", "--verbose", "-v"]
    } else {
        &[]
    };
    options(
        rest,
        flags,
        VALUES,
        BOOLEANS,
        if build { None } else { Some(is_script) },
    )
}

/// Whether `rtk vitest ARGS` is a finite `vitest run` with reporter-free options.
/// `args` are those after `run`, which the rewrite strips.
pub fn vitest_eligible(args: &[String]) -> bool {
    let rest = args.strip_prefix(&["run".to_string()]).unwrap_or(args);
    options(
        rest,
        &["--passWithNoTests", "--no-file-parallelism", "--no-color"],
        &[
            "-c",
            "--config",
            "--root",
            "--dir",
            "--project",
            "-t",
            "--testNamePattern",
        ],
        &["--color"],
        None,
    )
}

/// Whether `deno <subcommand> ARGS` is a finite check or test run. Explicit
/// reporters and every unknown option stay with the upstream filters.
pub fn deno_eligible(subcommand: &str, args: &[String]) -> bool {
    let test = match subcommand {
        "check" => false,
        "test" => true,
        _ => return false,
    };
    let mut flags = vec![
        "--cached-only",
        "--no-remote",
        "--no-npm",
        "--no-config",
        "--no-lock",
        "--quiet",
        "-q",
    ];
    let mut values = vec!["-c", "--config", "--import-map", "--lock"];
    if test {
        flags.extend([
            "--no-check",
            "--fail-fast",
            "--allow-read",
            "--allow-write",
            "--allow-env",
            "--allow-net",
            "--allow-run",
            "--allow-sys",
            "--allow-ffi",
            "--allow-all",
            "-A",
        ]);
        values.extend([
            "--filter",
            "--jobs",
            "--allow-read",
            "--allow-write",
            "--allow-env",
            "--allow-net",
            "--allow-run",
            "--allow-sys",
            "--allow-ffi",
        ]);
    }
    options(args, &flags, &values, &[], None)
}

pub use crate::core::prefix_codec::run::run_exact;

pub const VITE: &str = "vite";

// Python's `\s` also matches U+001C..U+001F; kept for byte parity with legacy.
static VITE_ASSET: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"^((?:[^\s\x1c-\x1f/]+/)+)(.*[\s\x1c-\x1f]+\d+(?:\.\d+)?[\s\x1c-\x1f]+kB.*)$")
        .unwrap()
});

/// End of the shared directory prefix of a `vite build` asset line.
pub fn vite_split(line: &str) -> Option<usize> {
    VITE_ASSET.captures(line)?.get(1).map(|m| m.end())
}

/// Whether `vite ARGS` (or `npx --no-install vite ARGS`) is a finite local build.
/// `argv` starts with the program.
pub fn vite_eligible(argv: &[String]) -> bool {
    let words: Vec<&str> = argv.iter().map(String::as_str).collect();
    let rest = match words.as_slice() {
        [tool, rest @ ..] if basename(tool) == "vite" => rest,
        [tool, "--no-install", "vite", rest @ ..] if basename(tool) == "npx" => rest,
        _ => return false,
    };
    if rest.first() != Some(&"build") {
        return false;
    }
    const VALUES: [&str; 12] = [
        "--target",
        "--outDir",
        "--assetsDir",
        "--assetsInlineLimit",
        "-c",
        "--config",
        "--base",
        "-l",
        "--logLevel",
        "--configLoader",
        "-m",
        "--mode",
    ];
    const BOOLEAN: [&str; 2] = ["--emptyOutDir", "--clearScreen"];
    let optional = |key: &str| -> Option<&[&str]> {
        match key {
            "--sourcemap" => Some(&["inline", "hidden", "true", "false"]),
            "--minify" => Some(&["oxc", "terser", "esbuild", "true", "false"]),
            _ => None,
        }
    };
    let mut positional = 0;
    let mut index = 1;
    while index < rest.len() {
        let arg = rest[index];
        let (key, value) = match arg.split_once('=') {
            Some((key, value)) => (key, Some(value)),
            None => (arg, None),
        };
        if VALUES.contains(&key) {
            match value {
                None => {
                    index += 1;
                    if rest.get(index).is_none_or(|next| next.starts_with('-')) {
                        return false;
                    }
                }
                Some("") => return false,
                Some(_) => {}
            }
        } else if BOOLEAN.contains(&key) {
            if value.is_some_and(|v| v != "true" && v != "false") {
                return false;
            }
        } else if let Some(allowed) = optional(key) {
            match value {
                Some(v) if !allowed.contains(&v) => return false,
                Some(_) => {}
                None => {
                    if rest
                        .get(index + 1)
                        .is_some_and(|next| allowed.contains(next))
                    {
                        index += 1;
                    }
                }
            }
        } else if arg.starts_with('-') {
            return false;
        } else {
            positional += 1;
            if positional > 1 {
                return false;
            }
        }
        index += 1;
    }
    true
}

/// Run a finite `vite build` (program first in `argv`) intact; `None` when the
/// form is not reviewed.
pub fn try_run_vite(argv: &[String]) -> Option<anyhow::Result<i32>> {
    if !vite_eligible(argv) {
        return None;
    }
    let mut cmd = crate::core::utils::resolved_command(&argv[0]);
    cmd.args(&argv[1..]);
    let label = crate::core::shell::display_command(argv);
    Some(run_exact(cmd, &label, VITE, vite_split))
}

fn basename(program: &str) -> &str {
    std::path::Path::new(program)
        .file_name()
        .and_then(|name| name.to_str())
        .unwrap_or(program)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::core::prefix_codec;

    fn argv(args: &[&str]) -> Vec<String> {
        args.iter().map(|arg| arg.to_string()).collect()
    }

    fn tsc(args: &[&str]) -> bool {
        tsc_eligible(&argv(args))
    }

    #[test]
    fn tsc_finite_forms_are_eligible() {
        assert!(tsc(&[]));
        assert!(tsc(&["--noEmit", "-p", "tsconfig.json"]));
        assert!(tsc(&["--build", "packages/a", "--verbose"]));
        assert!(tsc(&["--pretty", "false", "--strict", "src/space name.ts"]));
    }

    #[test]
    fn tsc_other_forms_stay_upstream() {
        for args in [
            &["--watch"][..],
            &["--watch=false"],
            &["--listFiles"],
            &["--listEmittedFiles"],
            &["--generateTrace", "trace"],
            &["--showConfig"],
            &["--build", "--clean"],
            &["@args.txt"],
            &["-p"],
            &["--pretty=maybe"],
            &["--unknown"],
            &["src/readme.md"],
        ] {
            assert!(!tsc(args), "{args:?}");
        }
    }

    #[test]
    fn typescript_repeated_locations_keep_every_code_and_line() {
        let mut raw = String::new();
        for i in 0..40 {
            raw.push_str(&format!(
                "project with spaces/long_component_directory/shared_diagnostics/module.ts({i},7): error TS2322: distinct message {i}\n"
            ));
        }
        raw.push_str("UNKNOWN line\nFound 40 errors.\n");
        let packed = prefix_codec::compact(raw.as_bytes(), TYPESCRIPT, typescript_split);
        assert!(packed.len() < raw.len());
        assert_eq!(prefix_codec::expand(&packed, TYPESCRIPT), raw.as_bytes());
        let text = String::from_utf8(packed).unwrap();
        assert!(text.contains("UNKNOWN line\nFound 40 errors."));
        for i in 0..40 {
            assert!(text.contains(&format!("({i},7): error TS2322: distinct message {i}")));
        }
    }

    #[test]
    fn unrecognized_unsafe_and_literal_streams_stay_raw() {
        let cases: [&[u8]; 9] = [
            b"",
            b"plain result\n",
            b"bad\xff\n",
            b"ansi\x1b[0m\n",
            b"CR\r\n",
            b"binary\0\n",
            b"incomplete",
            b"@0:literal\n",
            b"@0=\"literal\"\n",
        ];
        for raw in cases {
            assert_eq!(
                prefix_codec::compact(raw, TYPESCRIPT, typescript_split),
                raw
            );
        }
    }

    fn vitest(args: &[&str]) -> bool {
        vitest_eligible(&argv(args))
    }

    #[test]
    fn vitest_finite_forms_are_eligible() {
        assert!(vitest(&[]));
        assert!(vitest(&["run"]));
        assert!(vitest(&["--config=vitest.config.js", "src/a.test.ts"]));
        assert!(vitest(&[
            "run",
            "--config=vitest.config.js",
            "src/a.test.ts"
        ]));
        assert!(vitest(&["--color", "false", "--no-color"]));
    }

    #[test]
    fn vitest_other_forms_stay_upstream() {
        for args in [
            &["--watch"][..],
            &["run", "--watch"],
            &["--reporter=verbose"],
            &["--reporter", "json"],
            &["--outputFile=results.json"],
            &["--config"],
            &["--config", "--watch"],
            &["--color=maybe"],
        ] {
            assert!(!vitest(args), "{args:?}");
        }
    }

    #[test]
    fn vitest_every_file_record_keeps_its_line() {
        let mut raw = String::new();
        for i in 0..40 {
            raw.push_str(&format!(
                " ✓ tests/long_component_directory/shared_suite_directory/case{i}.test.js (1 test) {i}ms\n"
            ));
        }
        raw.push_str("UNKNOWN console and skipped reason\nTests 40 passed\n");
        let packed = prefix_codec::compact(raw.as_bytes(), VITEST, vitest_split);
        assert!(packed.len() < raw.len());
        assert_eq!(prefix_codec::expand(&packed, VITEST), raw.as_bytes());
        assert!(
            String::from_utf8(packed)
                .unwrap()
                .contains("UNKNOWN console")
        );
    }

    #[test]
    fn vitest_run_matches_legacy_bytes() {
        golden(
            "vitest-run",
            VITEST,
            vitest_split,
            [
                include_bytes!("testdata/vitest-run_native.stdout"),
                include_bytes!("testdata/vitest-run_legacy.stdout"),
                include_bytes!("testdata/vitest-run_native.stderr"),
                include_bytes!("testdata/vitest-run_legacy.stderr"),
            ],
        );
    }

    fn deno(subcommand: &str, args: &[&str]) -> bool {
        deno_eligible(subcommand, &argv(args))
    }

    #[test]
    fn deno_finite_forms_are_eligible() {
        assert!(deno("check", &["src/a.ts"]));
        assert!(deno("test", &["--no-check", "src/a_test.ts"]));
        assert!(deno(
            "test",
            &["--allow-read=/tmp", "--filter", "chosen test"]
        ));
    }

    #[test]
    fn deno_other_forms_stay_upstream() {
        assert!(!deno("run", &["a.ts"]));
        assert!(!deno("lint", &[]));
        assert!(!deno("test", &["--watch"]));
        assert!(!deno("test", &["--reporter=dot"]));
        assert!(!deno("test", &["--junit-path=out.xml"]));
        assert!(!deno("check", &["--json"]));
        assert!(!deno("test", &["--", "--watch"]));
        assert!(!deno("check", &["--fail-fast"]));
    }

    #[test]
    fn deno_every_stack_frame_keeps_its_line() {
        let mut raw = String::new();
        for i in 0..40 {
            raw.push_str(&format!(
                "    at file:///long_component_directory/shared_suite_directory/source.ts:{i}:7\n"
            ));
        }
        raw.push_str("pass identity ... ok\nskip reason ... ignored\nUNKNOWN\n");
        let packed = prefix_codec::compact(raw.as_bytes(), DENO, deno_split);
        assert!(packed.len() < raw.len());
        assert_eq!(prefix_codec::expand(&packed, DENO), raw.as_bytes());
        assert!(String::from_utf8(packed).unwrap().contains("UNKNOWN"));
    }

    #[test]
    fn deno_test_and_check_match_legacy_bytes() {
        golden(
            "deno-test",
            DENO,
            deno_split,
            [
                include_bytes!("testdata/deno-test_native.stdout"),
                include_bytes!("testdata/deno-test_legacy.stdout"),
                include_bytes!("testdata/deno-test_native.stderr"),
                include_bytes!("testdata/deno-test_legacy.stderr"),
            ],
        );
        golden(
            "deno-check",
            DENO,
            deno_split,
            [
                include_bytes!("testdata/deno-check_native.stdout"),
                include_bytes!("testdata/deno-check_legacy.stdout"),
                include_bytes!("testdata/deno-check_native.stderr"),
                include_bytes!("testdata/deno-check_legacy.stderr"),
            ],
        );
    }

    fn golden(name: &str, kind: &str, split: fn(&str) -> Option<usize>, files: [&[u8]; 4]) {
        let [native_out, legacy_out, native_err, legacy_err] = files;
        assert_eq!(
            prefix_codec::compact(native_out, kind, split),
            legacy_out,
            "{name} stdout"
        );
        assert_eq!(
            prefix_codec::compact(native_err, kind, split),
            legacy_err,
            "{name} stderr"
        );
        assert_eq!(prefix_codec::expand(legacy_out, kind), native_out);
        assert_eq!(prefix_codec::expand(legacy_err, kind), native_err);
    }

    #[test]
    fn tsc_errors_match_legacy_bytes() {
        golden(
            "tsc-errors",
            TYPESCRIPT,
            typescript_split,
            [
                include_bytes!("testdata/tsc-errors_native.stdout"),
                include_bytes!("testdata/tsc-errors_legacy.stdout"),
                include_bytes!("testdata/tsc-errors_native.stderr"),
                include_bytes!("testdata/tsc-errors_legacy.stderr"),
            ],
        );
    }
}
