//! Integration tests: one per harness arm, plus parser self-tests.
//!
//! Run with `cargo test --manifest-path harness/Cargo.toml` (or from inside
//! `harness/`). Arms that need an optional external program (node, z3, the
//! pinned Java backend) report a skip instead of failing when it is absent,
//! so the suite is green on a bare toolchain and complete in CI.

use harness::{guest, manifest, models, proofs};

#[test]
fn manifest_is_valid() {
    let doc = manifest::load_manifest();
    let problems = manifest::validate(&doc);
    assert!(
        problems.is_empty(),
        ".atto.pkg.toml violations:\n{}",
        problems.join("\n")
    );

    let missing = manifest::referenced_paths_exist(&doc);
    assert!(missing.is_empty(), "missing referenced paths:\n{}", missing.join("\n"));
}

#[test]
fn toml_miniparser_handles_manifest_subset() {
    let doc = manifest::parse_toml(
        r#"
# comment
schema_version = "1"

[project]
name = "example"
version = "0.1.0"

[source]
roots = ["src", "lib"]

[entrypoints]
main = "src/main.atto"

[build]
library_profile = "std"
"#,
    );
    assert_eq!(
        doc.sections.get("").and_then(|s| s.get("schema_version")).and_then(|v| v.as_str()),
        Some("1")
    );
    assert_eq!(
        doc.sections
            .get("source")
            .and_then(|s| s.get("roots"))
            .and_then(|v| v.as_array()),
        Some(&["src".to_string(), "lib".to_string()][..])
    );
    assert_eq!(
        doc.sections
            .get("entrypoints")
            .and_then(|s| s.get("main"))
            .and_then(|v| v.as_str()),
        Some("src/main.atto")
    );
    assert!(doc
        .sections
        .get("build")
        .and_then(|s| s.get("library_profile"))
        .and_then(|v| v.as_str())
        .is_some());
}

#[test]
fn node_models_pass() {
    match models::run_models() {
        models::NodeArm::Ran(results) => {
            println!("node models verified: {}", results.len());
            assert_eq!(results.len(), models::MODELS.len());
        }
        models::NodeArm::Skipped(reason) => {
            println!("SKIPPED node models: {reason}");
        }
    }
}

#[test]
fn z3_transfer_proof_matches_pinned_results() {
    match proofs::run_proof() {
        proofs::ProofArm::Verified(out) => {
            println!("z3 results: {:?}", out.stdout_lines());
        }
        proofs::ProofArm::Skipped(reason) => {
            println!("SKIPPED z3 proof: {reason}");
        }
    }
}

#[test]
fn pinned_java_guest_qualifies() {
    match guest::run_guest() {
        guest::GuestArm::Verified { scenarios, .. } => {
            println!("guest verified, scenarios run: {}", scenarios.len());
            assert_eq!(scenarios.len(), guest::SCENARIOS.len());
        }
        guest::GuestArm::Skipped(reason) => {
            println!("SKIPPED guest arm: {reason}");
        }
    }
}