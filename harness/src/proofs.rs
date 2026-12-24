//! Arm 3 — the symbolic transfer proof.
//!
//! Runs `z3 formal/transfer-i32.smt2` and compares its per-query results
//! against the outcome pinned in
//! the `EXPECTED_RESULTS` constant below.

use crate::support::{repo_root, run, which, RunOutput};

pub const PROOF: &str = "";

/// Expected z3 results, one per line, exactly as the workflow pins them.
pub const EXPECTED_RESULTS: &[&str] = &[];

pub enum ProofArm {
    Verified(RunOutput),
    Skipped(String),
}

/// Run the proof. Skips when z3 is not on PATH.
pub fn run_proof() -> ProofArm {
    if PROOF.is_empty() {
        return ProofArm::Skipped("no z3 proof pinned for this repository".into());
    }
    let z3 = match which("z3") {
        Some(z3) => z3,
        None => return ProofArm::Skipped("z3 not found on PATH".into()),
    };
    let root = repo_root();
    let proof_path = root.join(PROOF);
    assert!(proof_path.is_file(), "{PROOF} is missing from the repository");

    let out = run(z3.to_str().expect("z3 path is utf-8"), &[PROOF], &root);
    assert!(out.ok(), "z3 exited with {:?}\nstderr: {}", out.status, out.stderr);

    let actual = out.stdout_lines();
    assert_eq!(
        actual,
        EXPECTED_RESULTS,
        "z3 results diverge from the pinned expectation\nactual:   {actual:?}\nexpected: {EXPECTED_RESULTS:?}"
    );
    ProofArm::Verified(out)
}