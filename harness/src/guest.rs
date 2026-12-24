//! Arm 4 — the real Atto guest, driven by the pinned Java backend.
//!
//! Gated on two environment variables so the arm is skipped locally (and in
//! light CI jobs) unless a compiled backend is at hand:
//!
//! - `ATTO_COMPILER_CLASSES` — absolute path to the backend's `target/classes`.
//! - `ATTO_CLASSPATH_FILE` — path to a file whose contents are the backend's
//!   dependency classpath (Maven `dependency:build-classpath` output).
//!
//! When both are set this arm mirrors `.github/workflows/verification-harness.yml`:
//! `OresMain --check` on the repository, `OresMain` on the manifest entry
//! point, and `OresMain` on the scenario file under `tests/scenarios/`.

use std::path::PathBuf;

use crate::support::{repo_root, run};

/// Scenario files under `tests/scenarios/`, each paired with the exact
/// stdout line the guest must print.
pub const SCENARIOS: &[(&str, &str)] = &[
    ("tests/scenarios/cim_fixture.atto", "PASS cim-fixture"),
];

/// The pinned backend commit, matching `COMPILER_SHA` in
/// `.github/workflows/verification-harness.yml`. Informational here; CI enforces it.
pub const PINNED_COMPILER_SHA: &str = "473606254a04518d94efcd1714814ce359619743";

pub struct GuestConfig {
    pub classes: PathBuf,
    pub classpath: String,
}

pub enum GuestArm {
    Verified {
        check: crate::support::RunOutput,
        entrypoint: crate::support::RunOutput,
        scenarios: Vec<(String, crate::support::RunOutput)>,
    },
    Skipped(String),
}

/// Resolve the guest configuration from the environment.
pub fn config_from_env() -> Option<GuestConfig> {
    let classes = std::env::var("ATTO_COMPILER_CLASSES").ok()?;
    let classpath_file = std::env::var("ATTO_CLASSPATH_FILE").ok()?;
    let classpath = std::fs::read_to_string(&classpath_file)
        .unwrap_or_else(|err| panic!("failed to read {classpath_file}: {err}"))
        .trim()
        .to_string();
    Some(GuestConfig {
        classes: PathBuf::from(classes),
        classpath,
    })
}

/// Run the guest arm. Skips when the environment gate is unset.
pub fn run_guest() -> GuestArm {
    let config = match config_from_env() {
        Some(config) => config,
        None => {
            return GuestArm::Skipped(
                "ATTO_COMPILER_CLASSES / ATTO_CLASSPATH_FILE unset; \
                 build the pinned backend and set both to qualify the guest"
                    .into(),
            )
        }
    };
    let root = repo_root();
    let cp = format!(
        "{}:{}",
        config.classes.display(),
        config.classpath
    );
    let java = std::env::var("ATTO_JAVA").unwrap_or_else(|_| "java".to_string());

    let launch = |extra: &[&str]| {
        let mut args = vec![
            "--enable-native-access=ALL-UNNAMED",
            "--sun-misc-unsafe-memory-access=allow",
            "-Dpolyglot.engine.WarnInterpreterOnly=false",
            "-cp",
            cp.as_str(),
            "dev.oreslang.launcher.OresMain",
        ];
        args.extend_from_slice(extra);
        run(&java, &args, &root)
    };

    // 1. --check on the whole repository (manifest discovery from cwd).
    let check = launch(&["--check"]);
    assert!(
        check.ok(),
        "OresMain --check failed\n--- stdout ---\n{}\n--- stderr ---\n{}",
        check.stdout,
        check.stderr,
    );

    // 2. Execute the manifest entrypoint; stdout must match exactly.
    let entrypoint = launch(&[]);
    assert!(
        entrypoint.ok() && entrypoint.stdout.trim() == "CIM_GUEST_OK",
        "guest entrypoint diverged\nexit: {:?}\nstdout: {}\nstderr: {}",
        entrypoint.status,
        entrypoint.stdout,
        entrypoint.stderr,
    );

    // 3. Execute each scenario file directly.
    let mut scenarios = Vec::new();
    for (path, expected) in SCENARIOS {
        let out = launch(&[path]);
        assert!(
            root.join(path).is_file(),
            "scenario {path} is missing from the repository"
        );
        assert!(
            out.ok() && out.stdout.trim() == *expected,
            "scenario {path} diverged\nexit: {:?}\nexpected: {expected}\nstdout: {}\nstderr: {}",
            out.status,
            out.stdout,
            out.stderr,
        );
        scenarios.push(((*path).to_string(), out));
    }

    GuestArm::Verified {
        check,
        entrypoint,
        scenarios,
    }
}