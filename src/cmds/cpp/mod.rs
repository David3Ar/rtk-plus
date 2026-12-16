//! rtk-plus: lossless C/C++ build output (compilers, make, ninja, cmake).
//!
//! The command runs once and keeps its exit code. Diagnostics that repeat a
//! file name share one dictionary entry ([`crate::core::prefix_codec`]). Output
//! that would not shrink enough comes back byte for byte. `ctest` is a test run
//! and stays with upstream's summary (see `cmake_cmd`).
//!
//! Only plain, human-readable invocations are routed. Machine interfaces
//! (preprocessor output, dependency files, JSON/SARIF diagnostics, response
//! files, dry runs, databases) stay native.

use anyhow::Result;

use crate::core::prefix_codec::run::run_encoded;
use crate::core::utils::resolved_command;

pub mod cmake_cmd;
pub mod compiler_cmd;
pub mod make_cmd;

/// Which codec sees the output of a routed command.
#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Route {
    /// stdout and stderr both go through the diagnostics codec.
    Diagnostics,
}

/// Last path component, as `Path(command).name` reads it.
pub(crate) fn basename(command: &str) -> &str {
    command
        .trim_end_matches('/')
        .rsplit('/')
        .next()
        .unwrap_or("")
}

/// The route for `argv` (program first), or `None` when it stays native.
pub fn route(argv: &[String]) -> Option<Route> {
    let program = argv.first()?;
    let name = basename(program);
    if compiler_cmd::is_compiler(program) {
        return compiler_cmd::eligible(argv).then_some(Route::Diagnostics);
    }
    if cmake_cmd::TOOLS.contains(&name) {
        return cmake_cmd::eligible(argv).then_some(Route::Diagnostics);
    }
    if make_cmd::TOOLS.contains(&name) {
        return make_cmd::eligible(argv).then_some(Route::Diagnostics);
    }
    None
}

/// Run `argv` through its route. `None` when the command is not routed, so the
/// caller keeps its usual behaviour.
pub fn try_run(argv: &[String]) -> Option<Result<i32>> {
    let route = route(argv)?;
    let mut cmd = resolved_command(&argv[0]);
    cmd.args(&argv[1..]);
    let label = crate::core::shell::display_command(argv);
    Some(match route {
        Route::Diagnostics => run_encoded(
            cmd,
            &label,
            |raw, _| compiler_cmd::compact(raw),
            |raw, _| compiler_cmd::compact(raw),
        ),
    })
}

#[cfg(test)]
pub(crate) mod testutil {
    use std::path::Path;

    pub fn golden(case: &str, file: &str) -> Vec<u8> {
        let path = Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("src/cmds/cpp/testdata")
            .join(case)
            .join(file);
        std::fs::read(&path).unwrap_or_else(|e| panic!("{}: {e}", path.display()))
    }

    pub fn args(words: &[&str]) -> Vec<String> {
        words.iter().map(|w| w.to_string()).collect()
    }
}
