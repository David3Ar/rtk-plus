//! Finite `make`/`gmake`/`ninja` builds. Utility, database and dry-run
//! interfaces stay native; the output uses the compiler diagnostics codec.

use super::basename;

pub const TOOLS: [&str; 3] = ["make", "gmake", "ninja"];

const NINJA_FLAGS: [&str; 3] = ["-v", "--verbose", "--quiet"];
const MAKE_FLAGS: [&str; 17] = [
    "-s",
    "--silent",
    "--quiet",
    "-k",
    "--keep-going",
    "-B",
    "--always-make",
    "-i",
    "--ignore-errors",
    "-r",
    "--no-builtin-rules",
    "-R",
    "--no-builtin-variables",
    "-e",
    "--environment-overrides",
    "-w",
    "--print-directory",
];
const NINJA_VALUES: [&str; 5] = ["-C", "-f", "-j", "-k", "-l"];
const MAKE_VALUES: [&str; 11] = [
    "-C",
    "--directory",
    "-f",
    "--file",
    "--makefile",
    "-I",
    "--include-dir",
    "-j",
    "--jobs",
    "-l",
    "--load-average",
];

/// Python's `str.replace(".", "", 1).isdigit()` for an ASCII job count.
fn is_job_count(arg: &str) -> bool {
    let number = arg.replacen('.', "", 1);
    !number.is_empty() && number.bytes().all(|b| b.is_ascii_digit())
}

/// `argv` starts with the build tool.
pub fn eligible(argv: &[String]) -> bool {
    let Some(program) = argv.first().map(|p| basename(p)) else {
        return false;
    };
    if !TOOLS.contains(&program) {
        return false;
    }
    let ninja = program == "ninja";
    let values: &[&str] = if ninja { &NINJA_VALUES } else { &MAKE_VALUES };
    let is_flag = |arg: &str| {
        if ninja {
            NINJA_FLAGS.contains(&arg)
        } else {
            MAKE_FLAGS.contains(&arg) || arg == "--no-print-directory"
        }
    };
    let mut index = 1;
    while index < argv.len() {
        let arg = argv[index].as_str();
        if ["-fdiagnostics-format", "--json", "--xml"]
            .iter()
            .any(|x| arg.contains(x))
        {
            return false;
        }
        if is_flag(arg) {
            // known flag
        } else if values.contains(&arg) {
            if !ninja && ["-j", "--jobs", "-l", "--load-average"].contains(&arg) {
                if argv.get(index + 1).is_some_and(|next| is_job_count(next)) {
                    index += 1;
                }
            } else if index + 1 < argv.len() {
                index += 1;
            } else {
                return false;
            }
        } else if arg.starts_with('-')
            && !values.iter().any(|option| {
                if option.starts_with("--") {
                    arg.starts_with(&format!("{option}="))
                } else {
                    arg.starts_with(option) && arg.len() > option.len()
                }
            })
        {
            return false;
        }
        index += 1;
    }
    true
}

#[cfg(test)]
mod tests {
    use super::super::testutil::args;
    use super::*;

    fn eligible_line(line: &str) -> bool {
        eligible(&args(&line.split(' ').collect::<Vec<_>>()))
    }

    #[test]
    fn human_builds_are_eligible() {
        for line in [
            "make",
            "make -C build -j2 all",
            "make -f Makefile CXX=g++-16",
            "/usr/bin/make -k all",
            "gmake --jobs=2 --no-print-directory",
            "ninja -C build -j2 -v",
            "/opt/homebrew/bin/ninja -k 0 app",
            "make -j",
            "make -j 4 -l 2.5",
        ] {
            assert!(eligible_line(line), "{line}");
        }
    }

    #[test]
    fn unreviewed_modes_and_machine_flags_stay_native() {
        for line in [
            "make -p",
            "make --print-data-base",
            "make -n",
            "make -qp",
            "make --help",
            "make -f",
            "make CXXFLAGS=-fdiagnostics-format=sarif-stderr",
            "ninja -t compdb",
            "ninja -tgraph",
            "ninja -n",
            "ninja -d explain",
            "ninja --version",
            "cmake --build .",
        ] {
            assert!(!eligible_line(line), "{line}");
        }
        assert!(!eligible(&[]));
    }
}
