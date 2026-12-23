//! rtk-plus: finite package-manager script runs (`npm run build`,
//! `pnpm run lint`, `poetry run ruff check`, ...) run intact and keep every byte.
//!
//! The wrapper runs once with its exit code. Each stream goes through every
//! family codec independently and the shortest result wins, the raw bytes
//! included, so a dictionary is never stacked on another and nothing is
//! dropped. Ported from the legacy `package_routes.py` and `package_args.py`;
//! every form those did not review keeps the upstream behaviour. Installs
//! (`install`, `ci`, `sync`, `pip install`) are left to the upstream filters
//! on purpose: their output is progress and banners, and the legacy route
//! printed it all (pnpm install: 410 bytes native vs 41 upstream). Only the
//! measured scripts `build` and `lint` are taken over, plus `test` scripts:
//! those are not kept intact but summarised like the runner they call
//! (Vitest or `node --test`: the count when green, the failing tests with
//! their assertion and location when red; 1005 -> 573 bytes on the red Vitest
//! fixture). Another runner's output stays as printed. `typecheck` was not
//! measured and keeps upstream's script filters, and so does `pytest`.

use anyhow::Result;
use std::path::Path;

use crate::cmds::{cpp, go, js, jvm, python};
use crate::core::arg_tokenizer::{Dialect, Flag, Grammar, ValueSpec, tokenize_grammar};
use crate::core::prefix_codec::{self, run::run_encoded};
use crate::core::utils::resolved_command;

pub const KIND: &str = "packages";

/// A codec kind and the split function that finds its shareable prefixes.
type Candidate = (&'static str, fn(&str) -> Option<usize>);

const SCRIPTS: [&str; 2] = ["build", "lint"];

/// A test script run (`npm test`, `pnpm run test`, `yarn test`, ...): runs
/// once and is summarised by what its runner printed, like the runner itself.
fn test_script(argv: &[String]) -> bool {
    let name = basename(&argv[0]);
    let command_at = match name {
        "pnpm" => 1 + pnpm_filter_len(&argv[1..]),
        _ => 1,
    };
    let (script_at, direct) = match (name, argv.get(command_at).map(String::as_str)) {
        ("npm" | "pnpm" | "yarn", Some("test")) => (command_at, true),
        ("npm" | "pnpm" | "yarn" | "bun", Some("run")) => (command_at + 1, false),
        _ => return false,
    };
    (direct || argv.get(script_at).is_some_and(|script| script == "test"))
        && script_selectors(&argv[script_at + 1..])
}

const PNPM_FILTER: Flag = Flag::pair("F", "filter").takes(ValueSpec::value());
const PNPM_FILTER_GRAMMAR: Grammar = Grammar::new(Dialect::Posix, &[&[PNPM_FILTER]]);

/// Arguments taken by one leading pnpm workspace filter (`--filter api`,
/// `-F api`, `--filter=api`), 0 without one. One selected package prints its
/// script's output as `pnpm test` does; a selector that matches several
/// prefixes each line with the package, which no summary reads, so that
/// output stays as printed.
fn pnpm_filter_len(args: &[String]) -> usize {
    let tokens = tokenize_grammar(args, &PNPM_FILTER_GRAMMAR);
    let Some(first) = tokens.first().filter(|token| token.is(&PNPM_FILTER)) else {
        return 0;
    };
    if first.value(&tokens).is_none_or(str::is_empty) {
        return 0;
    }
    let last = first
        .linked
        .and_then(|value| tokens.get(value))
        .unwrap_or(first);
    last.source_index + 1
}

fn basename(program: &str) -> &str {
    Path::new(program)
        .file_name()
        .and_then(|name| name.to_str())
        .unwrap_or(program)
}

/// `package_args.script_selectors`: yarn versions read `--` differently, so it
/// is approved without being consumed.
fn script_selectors(rest: &[String]) -> bool {
    let selectors = match rest.first() {
        Some(first) if first == "--" => &rest[1..],
        _ => rest,
    };
    selectors
        .iter()
        .all(|arg| !arg.is_empty() && !arg.starts_with(['-', '@']) && !arg.contains('='))
}

/// A wrapped tool call (`ruff check`, `tsc --noEmit`) that is
/// itself a reviewed finite form. `tools` limits which tools may appear.
fn inner(args: &[String], tools: &[&str]) -> bool {
    let Some((program, rest)) = args.split_first() else {
        return false;
    };
    let name = basename(program);
    if !tools.contains(&name) {
        return false;
    }
    match name {
        "ruff" => python::ruff_exact::eligible(rest),
        "tsc" => js::exact::tsc_eligible(rest),
        _ => false,
    }
}

/// Whether `argv` (program first) is a reviewed finite wrapper call.
pub fn eligible(argv: &[String]) -> bool {
    if argv.len() < 2 {
        return false;
    }
    let name = basename(&argv[0]);
    let command = argv[1].as_str();
    let len = argv.len();
    if test_script(argv) {
        return true;
    }
    match name {
        "yarn" | "bun" => {
            command == "run"
                && len >= 3
                && SCRIPTS.contains(&argv[2].as_str())
                && script_selectors(&argv[3..])
        }
        "poetry" => command == "run" && inner(&argv[2..], &["ruff"]),
        "npm" | "pnpm" => {
            if command == "run" && len >= 3 && SCRIPTS.contains(&argv[2].as_str()) {
                // Literal selectors are safe; script flags and reporters need review.
                return len == 3
                    || (argv[3] == "--"
                        && argv[4..].iter().all(|arg| {
                            !arg.is_empty() && !arg.starts_with(['-', '@']) && !arg.contains('=')
                        }));
            }
            if name == "pnpm" && SCRIPTS.contains(&command) {
                return len == 2;
            }
            name == "pnpm" && command == "exec" && inner(&argv[2..], &["tsc"])
        }
        "uv" if command == "run" => {
            let mut index = 2;
            while index < len && argv[index].starts_with('-') {
                match argv[index].as_str() {
                    "--offline" | "--no-project" => index += 1,
                    "--python" if argv.get(index + 1).is_some_and(|v| !v.starts_with('-')) => {
                        index += 2
                    }
                    _ => return false,
                }
            }
            inner(&argv[index..], &["ruff"])
        }
        _ => false,
    }
}

/// The shortest of the raw bytes and every family codec's encoding of them.
/// Each candidate sees the original bytes: dictionaries are never stacked.
pub fn compact(raw: &[u8]) -> Vec<u8> {
    if let Some(protected) = prefix_codec::protect(raw, KIND) {
        return protected;
    }
    let candidates: [Candidate; 6] = [
        (python::ruff_exact::KIND, python::ruff_exact::split),
        (jvm::exact::GRADLE, jvm::exact::gradle_split),
        (go::exact::KIND, go::exact::split),
        (js::exact::TYPESCRIPT, js::exact::typescript_split),
        (js::exact::VITEST, js::exact::vitest_split),
        (js::exact::DENO, js::exact::deno_split),
    ];
    let mut best = raw.to_vec();
    let mut consider = |packed: Vec<u8>| {
        if packed.len() < best.len() {
            best = packed;
        }
    };
    consider(cpp::compiler_cmd::compact(raw));
    for (kind, split) in candidates {
        consider(prefix_codec::compact(raw, kind, split));
    }
    best
}

/// A line the package manager itself prints around a script, wherever its
/// stream put it: yarn's and bun's `$ vitest run` echo, yarn's run banner and
/// the lifecycle-failure trailers that repeat the exit code. npm's and pnpm's
/// `> pkg@1.0.0 test` / `> vitest run` header is taken by `test_summary`.
fn wrapper_line(line: &str) -> bool {
    let trimmed = line.trim();
    line.starts_with("$ ")
        || line.starts_with("yarn run v")
        || line.starts_with("npm error ")
        || line.starts_with("npm ERR! ")
        || trimmed.starts_with("ELIFECYCLE ")
        || trimmed.starts_with("[ELIFECYCLE] ")
        || line.starts_with("error Command failed with exit code ")
        || (line.starts_with("error: script \"") && line.contains("\" exited with code "))
        || line.starts_with("info Visit https://yarnpkg.com/")
        || (line.starts_with("Done in ") && line.ends_with('s'))
}

/// The test runner's summary without the wrapper's own lines: Vitest's or
/// `node --test`'s spec report. `None` for any other runner, whose output
/// then stays as printed.
fn test_summary(raw: &str) -> Option<String> {
    let clean = crate::core::utils::strip_ansi(raw);
    let mut body: Vec<&str> = Vec::new();
    let mut header = false;
    for line in clean.lines() {
        // npm and pnpm: "> pkg@1.0.0 test [path]" and the script's command under it.
        let script_header = line.starts_with("> ")
            && line[2..]
                .split_whitespace()
                .next()
                .is_some_and(|id| id.contains('@'));
        if script_header || (header && line.starts_with("> ")) {
            header = true;
            continue;
        }
        header = false;
        if !wrapper_line(line) {
            body.push(line);
        }
    }
    let body = body.join("\n");
    js::vitest_cmd::filter_vitest_default(&body)
        .or_else(|| crate::core::runner::node_spec_summary(&body))
}

/// Run `argv` intact when it is a reviewed wrapper call; `None` otherwise.
pub fn try_run(argv: &[String]) -> Option<Result<i32>> {
    if !eligible(argv) {
        return None;
    }
    let mut cmd = resolved_command(&argv[0]);
    cmd.args(&argv[1..]);
    let label = crate::core::shell::display_command(argv);
    if test_script(argv) {
        return Some(crate::core::runner::run_filtered_with_exit(
            cmd,
            &argv[0],
            &label,
            |raw, _| test_summary(raw).unwrap_or_else(|| raw.to_string()),
            crate::core::runner::RunOptions::with_tee("test_script"),
        ));
    }
    Some(run_encoded(
        cmd,
        &label,
        |raw, _| compact(raw),
        |raw, _| compact(raw),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn argv(line: &str) -> Vec<String> {
        line.split_whitespace().map(String::from).collect()
    }

    #[test]
    fn reviewed_wrappers_are_eligible() {
        for line in [
            "npm run build",
            "npm run lint -- src",
            "pnpm run lint",
            "pnpm lint",
            "pnpm build",
            "pnpm exec tsc --noEmit",
            "bun run build",
            "yarn run build -- src",
            "poetry run ruff check --output-format concise",
            // Test scripts are summarised like their runner.
            "npm test",
            "npm test -- unit",
            "npm run test -- unit",
            "pnpm test",
            "pnpm run test",
            "yarn test",
            "yarn run test",
            "bun run test",
            // One pnpm workspace filter before the script (2026-12-23).
            "pnpm --filter api test",
            "pnpm --filter=@scope/api test",
            "pnpm -F api run test",
            "pnpm -Fapi test -- unit",
            "uv run --offline ruff check --output-format=concise",
        ] {
            assert!(eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn pnpm_filter_grammar_matches_its_table() {
        use crate::core::arg_tokenizer::{TokenKind, assert_takes_value_table};
        assert_takes_value_table(
            &PNPM_FILTER_GRAMMAR,
            &[
                (TokenKind::Short, &["F"], Some(ValueSpec::value())),
                (TokenKind::Long, &["filter"], Some(ValueSpec::value())),
            ],
        );
    }

    #[test]
    fn pnpm_filter_forms_outside_the_review_keep_upstream() {
        for line in [
            // Several filters or a recursive run select several packages.
            "pnpm --filter a --filter b test",
            "pnpm -r test",
            "pnpm --recursive test",
            "pnpm --filter api test --watch",
            "pnpm --filter api build",
            "pnpm --filter= test",
            "pnpm --filter",
            "npm --filter api test",
        ] {
            assert!(!eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn other_forms_keep_upstream() {
        for line in [
            "npm",
            // Unmeasured scripts and tools keep upstream.
            "npm run typecheck",
            "pnpm typecheck",
            "npm run test -- --watch",
            "npm test --coverage",
            "poetry run ruff check",
            "poetry run pytest -q tests",
            "uv run --python 3.12 pytest -k smoke",
            "npm run dev",
            "npm run build --watch",
            "npm run build -- --watch",
            "npm install left-pad",
            "npm install --save-dev ./x",
            "npm lint",
            "pnpm install left-pad",
            "pnpm install --reporter ndjson",
            "pnpm exec eslint .",
            "bun test",
            "bun run dev",
            "yarn test --watch",
            "yarn add x",
            "poetry install --no-root",
            "poetry run python x.py",
            "pip install requests",
            "uv pip install requests",
            "uv sync --frozen",
            "uv run python x.py",
            "uv run --with x ruff check",
            "cargo build",
            // Installs keep the upstream filters.
            "npm install",
            "npm ci",
            "pnpm install --frozen-lockfile",
            "bun install",
            "yarn install",
            "poetry install",
            "pip install .",
            "uv pip install .",
            "uv sync --offline",
        ] {
            assert!(!eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn shortest_candidate_wins_and_roundtrips() {
        let raw: String = (0..30)
            .map(|i| format!("src/components/widgets/panel.ts({i},3): error TS2322: bad {i}\n"))
            .collect();
        let packed = compact(raw.as_bytes());
        assert!(packed.starts_with(b"RTK-PREFIX-v1 typescript "));
        assert!(packed.len() < raw.len());
        assert_eq!(
            prefix_codec::expand(&packed, js::exact::TYPESCRIPT),
            raw.as_bytes()
        );
        assert_eq!(compact(b"plain\n"), b"plain\n");
    }

    #[test]
    fn own_magic_is_protected() {
        let raw = b"RTK-PREFIX-v1 go (x)\n@0=\"p\"\n";
        let packed = compact(raw);
        assert!(packed.starts_with(b"RTK-PREFIX-v1 packages "));
        assert!(packed.ends_with(raw));
    }

    const VITEST_RED: &str = "\n> fixture@1.0.0 test\n> vitest run\n\n\n RUN  v5.0.1 /tmp/fx\n\n \u{276f} tests/broken.test.js (1 test | 1 failed) 4ms\n   \u{d7} MARKER 3ms\n \u{2713} tests/ok.test.js (4 tests) 2ms\n\n\u{23af}\u{23af}\u{23af} Failed Tests 1 \u{23af}\u{23af}\u{23af}\n\n FAIL  tests/broken.test.js > MARKER\nAssertionError: expected 1 to be 2\n \u{276f} tests/broken.test.js:2:44\n\n\u{23af}\u{23af}\u{23af}[1/1]\u{23af}\n\n Test Files  1 failed | 1 passed (2)\n      Tests  1 failed | 4 passed (5)\n   Start at  20:42:16\n   Duration  108ms (transform 48%)\n\n";

    #[test]
    fn plus_test_script_vitest_is_summarised_without_the_npm_header() {
        let out = test_summary(VITEST_RED).expect("vitest report");
        assert!(
            out.starts_with("Vitest: 1 failed | 4 passed (5), 2 files, 108ms"),
            "{out}"
        );
        assert!(out.contains("FAIL  tests/broken.test.js > MARKER"), "{out}");
        assert!(out.contains("expected 1 to be 2"), "{out}");
        assert!(out.contains("tests/broken.test.js:2:44"), "{out}");
        assert!(
            !out.contains("> fixture@1.0.0") && !out.contains("> vitest run"),
            "{out}"
        );
    }

    #[test]
    fn plus_test_script_drops_bun_and_pnpm_wrapper_lines() {
        let raw = VITEST_RED.replace("\n> fixture@1.0.0 test\n> vitest run\n", "$ vitest run\n")
            + "error: script \"test\" exited with code 1\n [ELIFECYCLE] Test failed. See above for more details.\n";
        let out = test_summary(&raw).expect("vitest report");
        assert!(!out.contains("$ vitest run"), "{out}");
        assert!(!out.contains("exited with code"), "{out}");
        assert!(!out.contains("ELIFECYCLE"), "{out}");
    }

    #[test]
    fn plus_test_script_node_spec_is_summarised() {
        let raw = "\n> fx@1.0.0 test\n> node --test\n\n\u{2714} ok (0.4ms)\n\u{2716} MARKER (0.5ms)\n  AssertionError: 1 !== 2\n\u{2139} tests 2\n\u{2139} suites 0\n\u{2139} pass 1\n\u{2139} fail 1\n\u{2139} cancelled 0\n\u{2139} skipped 0\n\u{2139} todo 0\n\u{2139} duration_ms 64.4\n\n\u{2716} failing tests:\n\ntest at test/a.test.js:3:1\n\u{2716} MARKER (0.5ms)\n  AssertionError: 1 !== 2\n";
        let out = test_summary(raw).expect("node spec report");
        assert!(out.contains("tests 2"), "{out}");
        assert!(out.contains("test/a.test.js:3:1"), "{out}");
        assert!(!out.contains("\u{2714} ok"), "{out}");
    }

    #[test]
    fn plus_test_script_other_runner_stays_as_printed() {
        let raw =
            "\n> fx@1.0.0 test\n> jest\n\nPASS src/a.test.js\nTests:       1 passed, 1 total\n";
        assert_eq!(test_summary(raw), None);
    }
}
