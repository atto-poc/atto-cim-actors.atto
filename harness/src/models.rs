//! Arm 2 — node models.
//!
//! Executes the bounded-model scripts under `formal/` and the reference
//! implementations under `reference/`, asserting each exits 0 — the same
//! files, when any are pinned.

use crate::support::{repo_root, run, which, RunOutput};

/// Every node model the repository pins, in workflow order.
pub const MODELS: &[&str] = &[];

pub enum NodeArm {
    Ran(Vec<(String, RunOutput)>),
    Skipped(String),
}

/// Run every model with `node`. Skips when node is not on PATH.
pub fn run_models() -> NodeArm {
    if MODELS.is_empty() {
        return NodeArm::Skipped("no node models pinned for this repository".into());
    }
    let node = match which("node") {
        Some(node) => node,
        None => return NodeArm::Skipped("node not found on PATH".into()),
    };
    let root = repo_root();
    let mut results = Vec::new();
    for model in MODELS {
        assert!(
            root.join(model).is_file(),
            "model {model} is missing from the repository"
        );
        let out = run(
            node.to_str().expect("node path is utf-8"),
            &[model],
            &root,
        );
        assert!(
            out.ok(),
            "node {model} exited with {:?}\n--- stdout ---\n{}\n--- stderr ---\n{}",
            out.status,
            out.stdout,
            out.stderr,
        );
        results.push(((*model).to_string(), out));
    }
    NodeArm::Ran(results)
}