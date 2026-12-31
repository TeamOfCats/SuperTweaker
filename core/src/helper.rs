use crate::engine::{open_native, CommandResult};
use crate::error::{Error, Result};
use crate::osinfo::current_os_name;
use crate::paths::{self, Trust};
use serde::Serialize;

#[derive(Debug, Serialize)]
pub struct HelperResponse {
    #[serde(rename = "exitCode")]
    pub exit_code: i32,
    pub results: Vec<CommandResult>,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub stderr: Option<String>,
}

pub fn run_helper(op: &str, ids: &[String], catalog_hash: Option<&str>) -> Result<HelperResponse> {
    if !matches!(op, "apply" | "restore" | "status") {
        return Err(Error::Helper(format!("invalid op {op}")));
    }
    if ids.is_empty() {
        return Err(Error::Helper("no tweak ids".into()));
    }
    for id in ids {
        if !valid_id(id) {
            return Err(Error::Helper(format!("rejected id {id}")));
        }
    }
    if !paths::is_privileged() {
        return Err(Error::NeedsAdmin("helper".into()));
    }
    let os_name = current_os_name();
    // Helper loads the catalog only from the install location and verifies its hash.
    let catalog_dir = paths::find_catalog_dir(os_name, Trust::Privileged)?;
    if let Some(expected) = catalog_hash {
        paths::verify_catalog_hash_arg(&catalog_dir, os_name, expected)?;
    } else {
        return Err(Error::Helper(
            "helper requires --catalog-hash matching the embedded catalog SHA-256".into(),
        ));
    }
    let mut engine = open_native(true)?;
    if engine.catalog.dir != catalog_dir {
        return Err(Error::Helper("helper catalog path mismatch".into()));
    }
    let mut results = Vec::new();
    let mut failed = 0;
    let ordered: Vec<String> = if op == "restore" {
        ids.iter().rev().cloned().collect()
    } else {
        ids.to_vec()
    };
    for id in ordered {
        if !engine.catalog.tweaks.contains_key(&id) {
            results.push(CommandResult {
                tweak_id: id,
                op: op.to_string(),
                exit_code: 2,
                stdout: String::new(),
                stderr: "tweak id not in allowlist".into(),
                exception_type: None,
                dry_run: false,
                status: None,
            });
            failed += 1;
            continue;
        }
        if let Some(tweak) = engine.catalog.tweaks.get(&id) {
            if !tweak.requires_admin {
                results.push(CommandResult {
                    tweak_id: id,
                    op: op.to_string(),
                    exit_code: 4,
                    stdout: String::new(),
                    stderr: "helper refuses user-level tweaks".into(),
                    exception_type: None,
                    dry_run: false,
                    status: None,
                });
                failed += 1;
                continue;
            }
        }
        let result = engine.apply_one(&id, op, false);
        if result.exit_code != 0 {
            failed += 1;
        }
        results.push(result);
    }
    Ok(HelperResponse {
        exit_code: if failed == 0 { 0 } else { 1 },
        results,
        stderr: None,
    })
}

pub fn parse_helper_args(args: &[String]) -> Result<(String, Vec<String>, Option<String>)> {
    // Accepted forms:
    // --helper apply id1,id2 --catalog-hash HEX
    // --helper apply id1 id2
    // --helper id1 apply   (legacy)
    if args.is_empty() {
        return Err(Error::Helper(
            "usage: --helper apply|restore|status id1,id2 --catalog-hash HEX".into(),
        ));
    }
    let mut catalog_hash = None;
    let mut filtered = Vec::new();
    let mut i = 0;
    while i < args.len() {
        if args[i] == "--catalog-hash" {
            if i + 1 >= args.len() {
                return Err(Error::Helper("missing --catalog-hash value".into()));
            }
            catalog_hash = Some(args[i + 1].clone());
            i += 2;
            continue;
        }
        filtered.push(args[i].clone());
        i += 1;
    }
    let args = &filtered;
    if args.is_empty() {
        return Err(Error::Helper("invalid helper arguments".into()));
    }
    let (op, rest) = if matches!(args[0].as_str(), "apply" | "restore" | "status" | "revert") {
        let op = if args[0] == "revert" {
            "restore"
        } else {
            args[0].as_str()
        };
        (op.to_string(), &args[1..])
    } else if args.len() >= 2 && matches!(args[1].as_str(), "apply" | "restore" | "status") {
        (args[1].clone(), &args[0..1])
    } else {
        return Err(Error::Helper("invalid helper arguments".into()));
    };
    let mut ids = Vec::new();
    for item in rest {
        for part in item.split(',') {
            let id = part.trim();
            if !id.is_empty() {
                if !valid_id(id) {
                    return Err(Error::Helper(format!("rejected id {id}")));
                }
                ids.push(id.to_string());
            }
        }
    }
    if ids.is_empty() {
        return Err(Error::Helper("helper accepts tweak ids only".into()));
    }
    Ok((op, ids, catalog_hash))
}

fn valid_id(id: &str) -> bool {
    !id.is_empty()
        && id.len() < 120
        && id
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || c == '_' || c == '-')
}
