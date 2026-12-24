//! Arm 1 — manifest validation with a hand-rolled TOML mini-parser.
//!
//! The parser covers exactly the subset `.atto.pkg.toml` uses: `[section]`
//! headers, `key = "string"` values, and `key = ["a", "b"]` string arrays.
//! No external crate, so the harness stays hermetic.

use std::collections::BTreeMap;
use std::path::Path;

use crate::support::repo_root;

/// Parsed manifest: section name -> (key -> value).
#[derive(Debug, Default)]
pub struct TomlDoc {
    pub sections: BTreeMap<String, BTreeMap<String, TomlValue>>,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum TomlValue {
    Str(String),
    Array(Vec<String>),
}

impl TomlValue {
    pub fn as_str(&self) -> Option<&str> {
        match self {
            TomlValue::Str(s) => Some(s),
            TomlValue::Array(_) => None,
        }
    }

    pub fn as_array(&self) -> Option<&[String]> {
        match self {
            TomlValue::Array(a) => Some(a),
            TomlValue::Str(_) => None,
        }
    }
}

/// Parse TOML text into a [`TomlDoc`].
pub fn parse_toml(text: &str) -> TomlDoc {
    let mut doc = TomlDoc::default();
    let mut section = String::new();
    for raw_line in text.lines() {
        let line = raw_line.trim();
        if line.is_empty() || line.starts_with('#') {
            continue;
        }
        if let Some(rest) = line.strip_prefix('[') {
            let name = rest
                .strip_suffix(']')
                .unwrap_or_else(|| panic!("unterminated section header in line: {raw_line}"))
                .trim()
                .to_string();
            section = name;
            doc.sections.entry(section.clone()).or_default();
            continue;
        }
        let (key, value) = line
            .split_once('=')
            .unwrap_or_else(|| panic!("expected key = value in line: {raw_line}"));
        let key = key.trim().to_string();
        let value = parse_value(value.trim());
        doc.sections
            .entry(section.clone())
            .or_default()
            .insert(key, value);
    }
    doc
}

fn parse_value(text: &str) -> TomlValue {
    if let Some(array) = text.strip_prefix('[').and_then(|t| t.strip_suffix(']')) {
        let items = array
            .split(',')
            .map(str::trim)
            .filter(|item| !item.is_empty())
            .map(unquote)
            .collect();
        return TomlValue::Array(items);
    }
    TomlValue::Str(unquote(text))
}

fn unquote(text: &str) -> String {
    text.strip_prefix('"')
        .and_then(|t| t.strip_suffix('"'))
        .map(str::to_string)
        .unwrap_or_else(|| text.to_string())
}

/// Load and parse the repository's `.atto.pkg.toml`.
pub fn load_manifest() -> TomlDoc {
    let path = repo_root().join(".atto.pkg.toml");
    let text = std::fs::read_to_string(&path)
        .unwrap_or_else(|err| panic!("failed to read {}: {err}", path.display()));
    parse_toml(&text)
}

/// Validate the manifest against the invariants every POC guest must hold.
/// Returns the list of violations (empty when valid).
pub fn validate(doc: &TomlDoc) -> Vec<String> {
    let mut problems = Vec::new();
    let root = repo_root();

    let top = |key: &str| -> Option<&TomlValue> {
        doc.sections.get("").and_then(|section| section.get(key))
    };
    let in_section = |section: &str, key: &str| -> Option<&TomlValue> {
        doc.sections.get(section).and_then(|s| s.get(key))
    };

    match top("schema_version").and_then(TomlValue::as_str) {
        Some("1") => {}
        other => problems.push(format!(
            "schema_version must be \"1\", found {:?}",
            other.map(str::to_string)
        )),
    }

    match in_section("project", "name").and_then(TomlValue::as_str) {
        Some("atto-cim-actors") => {}
        other => problems.push(format!(
            "project.name must be \"atto-cim-actors\", found {:?}",
            other.map(str::to_string)
        )),
    }
    if in_section("project", "version").and_then(TomlValue::as_str).is_none() {
        problems.push("project.version is required".into());
    }

    match in_section("source", "roots").and_then(TomlValue::as_array) {
        Some(roots) if roots.iter().any(|r| r == "src") => {}
        other => problems.push(format!(
            "source.roots must include \"src\", found {:?}",
            other.map(<[String]>::to_vec)
        )),
    }

    let entrypoint = match in_section("entrypoints", "main").and_then(TomlValue::as_str) {
        Some(main) => main.to_string(),
        None => {
            problems.push("entrypoints.main is required".into());
            String::new()
        }
    };
    if !entrypoint.is_empty() && !root.join(&entrypoint).is_file() {
        problems.push(format!(
            "entrypoints.main points at missing file {entrypoint}"
        ));
    }

    // The legacy manifest for this repo predates the [build] section; accept
    // either an explicit library_profile or its absence.
    if let Some(profile) = in_section("build", "library_profile").and_then(TomlValue::as_str) {
        if profile.is_empty() {
            problems.push("build.library_profile must not be empty".into());
        }
    }

    problems
}

/// Convenience: every source root and the entrypoint must exist on disk.
pub fn referenced_paths_exist(doc: &TomlDoc) -> Vec<String> {
    let root = repo_root();
    let mut missing = Vec::new();
    if let Some(roots) = doc
        .sections
        .get("source")
        .and_then(|s| s.get("roots"))
        .and_then(TomlValue::as_array)
    {
        for r in roots {
            if !root.join(r).is_dir() {
                missing.push(format!("source root {r} is not a directory"));
            }
        }
    }
    missing
}

/// Validate the manifest file at `path` (exposed for direct unit tests).
pub fn validate_file(path: &Path) -> Vec<String> {
    let text = std::fs::read_to_string(path).expect("manifest file readable");
    let doc = parse_toml(&text);
    let mut problems = validate(&doc);
    problems.extend(referenced_paths_exist(&doc));
    problems
}