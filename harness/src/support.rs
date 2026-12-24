//! Shared helpers: repository-root discovery, program lookup, and command
//! execution. Deliberately dependency-free so `cargo test` stays fast and
//! hermetic across the whole org.

use std::path::{Path, PathBuf};
use std::process::Command;

/// Absolute path of the repository root (the parent of this crate's
/// directory). Works both under local `cargo test` and CI.
pub fn repo_root() -> PathBuf {
    let manifest_dir = Path::new(env!("CARGO_MANIFEST_DIR"));
    manifest_dir
        .parent()
        .expect("harness crate must live directly under the repository root")
        .to_path_buf()
}

/// A program available on `PATH`, if any.
pub fn which(program: &str) -> Option<PathBuf> {
    let path_var = std::env::var_os("PATH")?;
    for dir in std::env::split_paths(&path_var) {
        let candidate = dir.join(program);
        if candidate.is_file() {
            return Some(candidate);
        }
    }
    None
}

/// Outcome of running an external program.
pub struct RunOutput {
    pub status: Option<i32>,
    pub stdout: String,
    pub stderr: String,
}

impl RunOutput {
    pub fn ok(&self) -> bool {
        self.status == Some(0)
    }

    /// Non-empty stdout lines, trimmed.
    pub fn stdout_lines(&self) -> Vec<String> {
        self.stdout
            .lines()
            .map(|line| line.trim().to_string())
            .filter(|line| !line.is_empty())
            .collect()
    }
}

/// Run `program` with `args` in `dir`, capturing stdout and stderr.
pub fn run(program: &str, args: &[&str], dir: &Path) -> RunOutput {
    let output = Command::new(program)
        .args(args)
        .current_dir(dir)
        .output()
        .unwrap_or_else(|err| panic!("failed to spawn {program}: {err}"));
    RunOutput {
        status: output.status.code(),
        stdout: String::from_utf8_lossy(&output.stdout).into_owned(),
        stderr: String::from_utf8_lossy(&output.stderr).into_owned(),
    }
}

/// Run a command, panicking with captured output on failure.
pub fn run_checked(program: &str, args: &[&str], dir: &Path) -> RunOutput {
    let out = run(program, args, dir);
    assert!(
        out.ok(),
        "`{program} {}` exited with {:?} in {}\n--- stdout ---\n{}\n--- stderr ---\n{}",
        args.join(" "),
        out.status,
        dir.display(),
        out.stdout,
        out.stderr,
    );
    out
}