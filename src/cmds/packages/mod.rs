//! rtk-plus: finite package-manager script runs (`npm run build`, `pnpm test`,
//! `poetry run ruff check`, ...) run intact and keep every byte.
//!
//! The wrapper runs once with its exit code. Each stream goes through every
//! family codec independently and the shortest result wins, the raw bytes
//! included, so a dictionary is never stacked on another and nothing is
//! dropped. Ported from the legacy `package_routes.py` and `package_args.py`;
//! every form those did not review keeps the upstream behaviour. Installs
//! (`install`, `ci`, `sync`, `pip install`) are left to the upstream filters
//! on purpose: their output is progress and banners, and the legacy route
//! printed it all (pnpm install: 410 bytes native vs 41 upstream).

use anyhow::Result;
use std::path::Path;

use crate::cmds::{cpp, go, js, jvm, python, rust};
use crate::core::prefix_codec::{self, run::run_encoded};
use crate::core::utils::resolved_command;

pub const KIND: &str = "packages";

/// A codec kind and the split function that finds its shareable prefixes.
type Candidate = (&'static str, fn(&str) -> Option<usize>);

const SCRIPTS: [&str; 4] = ["build", "test", "lint", "typecheck"];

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

/// `pytest` with reviewed flags, `-W/-k/-m` values and literal selectors.
fn pytest_eligible(args: &[String]) -> bool {
    const FLAGS: [&str; 6] = ["-q", "-v", "-vv", "-s", "-rs", "-ra"];
    const VALUES: [&str; 3] = ["-W", "-k", "-m"];
    let mut index = 0;
    while index < args.len() {
        let arg = args[index].as_str();
        let (key, value) = match arg.split_once('=') {
            Some((key, value)) => (key, Some(value)),
            None => (arg, None),
        };
        if FLAGS.contains(&arg) {
        } else if VALUES.contains(&key) {
            let value = match value {
                Some(value) => value,
                None => {
                    index += 1;
                    match args.get(index) {
                        Some(value) => value.as_str(),
                        None => return false,
                    }
                }
            };
            if value.is_empty() || value.starts_with(['-', '@']) {
                return false;
            }
        } else if arg.is_empty() || arg.starts_with(['-', '@']) || arg.contains('=') {
            return false;
        }
        index += 1;
    }
    true
}

/// A wrapped tool call (`ruff check`, `pytest -q`, `tsc --noEmit`) that is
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
        "pytest" => pytest_eligible(rest),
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
    match name {
        "yarn" | "bun" => {
            if command == "run" && len >= 3 && SCRIPTS.contains(&argv[2].as_str()) {
                return script_selectors(&argv[3..]);
            }
            // Direct `bun test`/`bun check` have no demonstrated codec yet.
            name == "yarn" && command == "test" && len == 2
        }
        "poetry" => command == "run" && inner(&argv[2..], &["pytest", "ruff"]),
        "npm" | "pnpm" => {
            if command == "run" && len >= 3 && SCRIPTS.contains(&argv[2].as_str()) {
                // Literal selectors are safe; script flags and reporters need review.
                return len == 3
                    || (argv[3] == "--"
                        && argv[4..].iter().all(|arg| {
                            !arg.is_empty() && !arg.starts_with(['-', '@']) && !arg.contains('=')
                        }));
            }
            let direct: &[&str] = if name == "pnpm" { &SCRIPTS } else { &["test"] };
            if direct.contains(&command) {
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
            inner(&argv[index..], &["pytest", "ruff"])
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
    let candidates: [Candidate; 9] = [
        (js::exact::VITE, js::exact::vite_split),
        (python::ruff_exact::KIND, python::ruff_exact::split),
        (jvm::exact::MAVEN, jvm::exact::maven_split),
        (jvm::exact::GRADLE, jvm::exact::gradle_split),
        (rust::exact::KIND, rust::exact::split),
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

/// Run `argv` intact when it is a reviewed wrapper call; `None` otherwise.
pub fn try_run(argv: &[String]) -> Option<Result<i32>> {
    if !eligible(argv) {
        return None;
    }
    let mut cmd = resolved_command(&argv[0]);
    cmd.args(&argv[1..]);
    let label = crate::core::shell::display_command(argv);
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
            "npm run test -- unit",
            "npm test",
            "pnpm run lint",
            "pnpm lint",
            "pnpm typecheck",
            "pnpm exec tsc --noEmit",
            "bun run build",
            "yarn run build -- src",
            "yarn test",
            "poetry run ruff check",
            "poetry run pytest -q tests",
            "uv run --offline ruff check",
            "uv run --python 3.12 pytest -k smoke",
        ] {
            assert!(eligible(&argv(line)), "{line}");
        }
    }

    #[test]
    fn other_forms_keep_upstream() {
        for line in [
            "npm",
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
}
