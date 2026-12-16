//! `cmake` (configure or `--build`) uses the compiler diagnostics codec.
//!
//! `ctest` is not routed here: upstream's `ctest_cmd` already reports a green run
//! as one counts line and every failure by name, with its output under
//! `--output-on-failure` (test-run rule, decision 2026-12-16).

use super::basename;

pub const TOOLS: [&str; 1] = ["cmake"];

/// `argv` starts with `cmake`. Informational, scripting, install and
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
        _ => false,
    }
}

#[cfg(test)]
mod tests {
    use super::super::testutil::args;
    use super::*;

    fn eligible_line(line: &str) -> bool {
        eligible(&args(&line.split(' ').collect::<Vec<_>>()))
    }

    #[test]
    fn reviewed_commands_are_eligible() {
        for line in [
            "cmake -S . -B build",
            "cmake .",
            "cmake --build build -j 2",
            "/opt/homebrew/bin/cmake --build build --target app",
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
            "ctest --test-dir build --output-on-failure",
            "ctest",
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
}
