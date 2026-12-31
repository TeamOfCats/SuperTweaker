use crate::catalog::Catalog;
use crate::engine::{open_fake, open_native, CommandResult, Engine};
use crate::error::{Error, Result};
use crate::export::{encode_script, render, Shell};
use crate::helper::{parse_helper_args, run_helper};
use crate::osinfo::{current_os_name, OsProfile};
use crate::paths::{self, Trust};
use crate::VERSION;
use serde::Serialize;
use std::env;
use std::fs;
use std::io::{self, Write};
use std::path::PathBuf;

#[derive(Debug, Serialize)]
struct JsonBatch {
    #[serde(rename = "protocolVersion")]
    protocol_version: u32,
    ok: bool,
    results: Vec<CommandResult>,
    #[serde(skip_serializing_if = "Option::is_none")]
    error: Option<String>,
}

pub fn run(args: &[String]) -> i32 {
    let json = args.iter().any(|arg| arg == "--json");
    match run_inner(args) {
        Ok(code) => code,
        Err(err) => {
            if json {
                let batch = JsonBatch {
                    protocol_version: crate::PROTOCOL_VERSION,
                    ok: false,
                    results: Vec::new(),
                    error: Some(err.to_string()),
                };
                if let Ok(text) = serde_json::to_string(&batch) {
                    println!("{text}");
                }
            }
            eprintln!("{err}");
            1
        }
    }
}

fn run_inner(args: &[String]) -> Result<i32> {
    let mut rest: Vec<String> = args.iter().skip(1).cloned().collect();
    rest.retain(|arg| arg != "--cli");
    if let Some(pos) = rest.iter().position(|arg| arg == "--helper") {
        rest.remove(pos);
        let mut out_path = None;
        if let Some(idx) = rest.iter().position(|arg| arg == "--out") {
            if idx + 1 < rest.len() {
                out_path = Some(rest[idx + 1].clone());
                rest.drain(idx..=idx + 1);
            }
        }
        let (op, ids, catalog_hash) = parse_helper_args(&rest)?;
        let response = run_helper(&op, &ids, catalog_hash.as_deref())?;
        let text = serde_json::to_string(&response)?;
        if let Some(path) = out_path {
            fs::write(path, &text)?;
        }
        println!("{text}");
        return Ok(response.exit_code);
    }

    let mut json = false;
    let mut lang = env::var("SUPERTWEAKER_LANG").unwrap_or_else(|_| "ru".into());
    let mut os_name = current_os_name().to_string();
    let mut fake = env::var("SUPERTWEAKER_BACKEND").ok().as_deref() == Some("fake");
    let mut i = 0;
    while i < rest.len() {
        match rest[i].as_str() {
            "--json" => {
                json = true;
                rest.remove(i);
            }
            "--fake" => {
                fake = true;
                rest.remove(i);
            }
            "--lang" if i + 1 < rest.len() => {
                lang = rest[i + 1].clone();
                rest.drain(i..=i + 1);
            }
            "--os" if i + 1 < rest.len() => {
                let requested = rest[i + 1].clone();
                if !matches!(requested.as_str(), "windows" | "macos" | "linux") {
                    return Err(Error::msg(format!("unknown os {requested}")));
                }
                os_name = requested;
                rest.drain(i..=i + 1);
            }
            _ => i += 1,
        }
    }

    if rest.is_empty() || matches!(rest[0].as_str(), "help" | "--help" | "-h") {
        print_help();
        return Ok(0);
    }

    match rest[0].as_str() {
        "version" => {
            println!("{VERSION}");
            Ok(0)
        }
        "list" => cmd_list(&rest[1..], &lang, &os_name, json, fake),
        "show" => cmd_show(&rest[1..], &os_name, json, fake),
        "apply" => cmd_mutate(&rest[1..], "apply", &os_name, json, fake),
        "revert" | "restore" => cmd_mutate(&rest[1..], "restore", &os_name, json, fake),
        "status" => cmd_mutate(&rest[1..], "status", &os_name, json, fake),
        "preset" => cmd_preset(&rest[1..], &lang, &os_name, json, fake),
        "export" => cmd_export(&rest[1..], &os_name, fake),
        "catalog" => cmd_catalog(&os_name, json, fake),
        "catalog-hash" => {
            println!("{}", paths::catalog_hash(&os_name)?);
            Ok(0)
        }
        other => {
            eprintln!("unknown command: {other}");
            Ok(2)
        }
    }
}

fn print_help() {
    println!("SuperTweaker {VERSION} CLI");
    println!("  list [--query Q] [--category C]");
    println!("  show <id>");
    println!("  apply|revert|status [--dry-run] <id>...");
    println!("  preset list|apply|revert <name>");
    println!("  export [--preset name] [--out file] [--shell bash|zsh|ps1|bat] [id...]");
    println!("  catalog");
    println!("  catalog-hash");
    println!("  version");
    println!("  --helper apply|restore|status id1,id2 --catalog-hash HEX");
    println!("  --json   machine-readable output");
}

fn catalog_override_set() -> bool {
    env::var("SUPERTWEAKER_CATALOG")
        .map(|value| !value.is_empty())
        .unwrap_or(false)
}

fn load_catalog(os_name: &str, fake: bool) -> Result<Catalog> {
    // The elevated helper never reads SUPERTWEAKER_CATALOG. The user CLI may,
    // including on an admin Windows session, so tests and local checkouts work.
    let privileged = if fake || catalog_override_set() {
        false
    } else {
        paths::is_privileged()
    };
    let trust = if privileged {
        Trust::Privileged
    } else {
        Trust::User
    };
    let dir = paths::find_catalog_dir(os_name, trust)?;
    Catalog::load(&dir, os_name)
}

fn cmd_list(args: &[String], lang: &str, os_name: &str, json: bool, fake: bool) -> Result<i32> {
    let catalog = load_catalog(os_name, fake)?;
    let mut query = None;
    let mut category = None;
    let mut i = 0;
    while i < args.len() {
        if matches!(args[i].as_str(), "--query" | "-q") && i + 1 < args.len() {
            query = Some(args[i + 1].to_lowercase());
            i += 2;
            continue;
        }
        if matches!(args[i].as_str(), "--category" | "-c") && i + 1 < args.len() {
            category = Some(args[i + 1].clone());
            i += 2;
            continue;
        }
        i += 1;
    }
    let mut rows = Vec::new();
    for tweak in catalog.tweaks.values() {
        if let Some(cat) = &category {
            if &tweak.ui_category != cat {
                continue;
            }
        }
        let blob = format!(
            "{} {} {} {}",
            tweak.id,
            tweak.title.text(lang),
            tweak.description.text(lang),
            tweak.tags.join(" ")
        )
        .to_lowercase();
        if let Some(q) = &query {
            if !blob.contains(q) {
                continue;
            }
        }
        rows.push(tweak);
    }
    if json {
        println!("{}", serde_json::to_string_pretty(&rows)?);
    } else {
        for tweak in rows {
            println!(
                "{}\t{}\t{}\t{}",
                tweak.id,
                tweak.title.text(lang),
                tweak.ui_category,
                if tweak.raw_fallback {
                    "raw"
                } else {
                    "declarative"
                }
            );
        }
    }
    Ok(0)
}

fn cmd_show(args: &[String], os_name: &str, _json: bool, fake: bool) -> Result<i32> {
    if args.is_empty() {
        eprintln!("show <id>");
        return Ok(2);
    }
    let catalog = load_catalog(os_name, fake)?;
    let tweak = catalog.get(&args[0])?;
    println!("{}", serde_json::to_string_pretty(tweak)?);
    Ok(0)
}

fn cmd_catalog(os_name: &str, json: bool, fake: bool) -> Result<i32> {
    let catalog = load_catalog(os_name, fake)?;
    let items: Vec<_> = catalog.tweaks.values().cloned().collect();
    if json {
        println!("{}", serde_json::to_string(&items)?);
    } else {
        println!("{}", serde_json::to_string_pretty(&items)?);
    }
    Ok(0)
}

fn cmd_mutate(args: &[String], op: &str, os_name: &str, json: bool, fake: bool) -> Result<i32> {
    let dry = args.iter().any(|a| a == "--dry-run");
    let ids: Vec<String> = args.iter().filter(|a| *a != "--dry-run").cloned().collect();
    if ids.is_empty() {
        eprintln!("{op} <id>...");
        return Ok(2);
    }
    let results = mutate_ids(&ids, op, dry, os_name, fake)?;
    emit_results(&results, json)?;
    Ok(if results.iter().all(|r| r.exit_code == 0) {
        0
    } else if results.iter().any(|r| r.exit_code == 2) {
        2
    } else {
        1
    })
}

fn mutate_ids(
    ids: &[String],
    op: &str,
    dry: bool,
    os_name: &str,
    fake: bool,
) -> Result<Vec<CommandResult>> {
    if fake {
        let dir = paths::find_catalog_dir(os_name, Trust::User)?;
        let data = paths::user_data_dir();
        let mut engine = open_fake(dir, data, os_name, true)?;
        return Ok(ids.iter().map(|id| engine.apply_one(id, op, dry)).collect());
    }
    let privileged = paths::is_privileged();
    // An elevated Windows session is still the user CLI, not the helper.
    // Checkout catalogs and SUPERTWEAKER_CATALOG stay readable there.
    let mut engine = if catalog_override_set() {
        crate::engine::open_native_with_trust(privileged, paths::Trust::User)?
    } else {
        open_native(privileged)?
    };
    if engine.catalog.os_name != os_name {
        // open_native uses the host OS catalog.
    }
    if !dry && op != "status" {
        let needs_admin = ids.iter().any(|id| {
            engine
                .catalog
                .tweaks
                .get(id)
                .map(|t| t.requires_admin)
                .unwrap_or(false)
        });
        if needs_admin && !privileged {
            return Err(Error::NeedsAdmin(ids.join(",")));
        }
    }
    let order: Vec<&String> = if op == "restore" {
        ids.iter().rev().collect()
    } else {
        ids.iter().collect()
    };
    Ok(order
        .into_iter()
        .map(|id| engine.apply_one(id, op, dry))
        .collect())
}

fn emit_results(results: &[CommandResult], json: bool) -> Result<()> {
    if json {
        let batch = JsonBatch {
            protocol_version: crate::PROTOCOL_VERSION,
            ok: results.iter().all(|r| r.exit_code == 0),
            results: results.to_vec(),
            error: None,
        };
        println!("{}", serde_json::to_string(&batch)?);
    } else {
        for result in results {
            println!(
                "{}\t{}\t{}\t{}",
                if result.exit_code == 0 { "ok" } else { "fail" },
                result.tweak_id,
                result.exit_code,
                result.stdout.replace('\n', " ").trim()
            );
            if result.exit_code != 0 && !result.stderr.is_empty() {
                eprintln!("{}", result.stderr);
            }
        }
    }
    Ok(())
}

fn cmd_preset(args: &[String], lang: &str, os_name: &str, json: bool, fake: bool) -> Result<i32> {
    if args.is_empty() {
        eprintln!("preset list|apply|revert");
        return Ok(2);
    }
    let dry = args.iter().any(|a| a == "--dry-run");
    let positional: Vec<&String> = args.iter().filter(|a| !a.starts_with('-')).collect();
    if positional.is_empty() {
        eprintln!("preset list|apply|revert");
        return Ok(2);
    }
    let catalog = load_catalog(os_name, fake)?;
    if positional[0] == "list" {
        if positional.len() != 1 {
            return Ok(2);
        }
        for (id, preset) in &catalog.presets {
            let ids = preset.tweaks.get(os_name).cloned().unwrap_or_default();
            println!("{id}\t{}\t{}", preset.title.text(lang), ids.len());
        }
        return Ok(0);
    }
    if !matches!(positional[0].as_str(), "apply" | "revert") || positional.len() != 2 {
        eprintln!("preset apply|revert <name>");
        return Ok(2);
    }
    let preset = catalog
        .presets
        .get(positional[1].as_str())
        .ok_or_else(|| Error::msg(format!("unknown preset {}", positional[1])))?;
    let ids = preset.tweaks.get(os_name).cloned().unwrap_or_default();
    let op = if positional[0] == "revert" {
        "restore"
    } else {
        "apply"
    };
    let mut mutate_args = ids;
    if dry {
        mutate_args.push("--dry-run".into());
    }
    cmd_mutate(&mutate_args, op, os_name, json, fake)
}

fn cmd_export(args: &[String], os_name: &str, fake: bool) -> Result<i32> {
    let mut preset = None;
    let mut output = None;
    let mut shell = match os_name {
        "windows" => "ps1".to_string(),
        _ => "bash".to_string(),
    };
    let mut ids = Vec::new();
    let mut i = 0;
    while i < args.len() {
        match args[i].as_str() {
            "--preset" if i + 1 < args.len() => {
                preset = Some(args[i + 1].clone());
                i += 2;
            }
            "--out" if i + 1 < args.len() => {
                output = Some(args[i + 1].clone());
                i += 2;
            }
            "--shell" if i + 1 < args.len() => {
                shell = args[i + 1].clone();
                i += 2;
            }
            other => {
                ids.push(other.to_string());
                i += 1;
            }
        }
    }
    let catalog = load_catalog(os_name, fake)?;
    if let Some(name) = preset {
        let chosen = catalog
            .presets
            .get(&name)
            .ok_or_else(|| Error::msg("unknown preset"))?;
        if let Some(list) = chosen.tweaks.get(os_name) {
            ids.splice(0..0, list.clone());
        }
    }
    ids.dedup();
    if ids.is_empty() {
        eprintln!("nothing to export");
        return Ok(2);
    }
    let mut tweaks = Vec::new();
    for id in &ids {
        tweaks.push(catalog.get(id)?.clone());
    }
    let shell = Shell::parse(&shell)?;
    let text = render(&tweaks, os_name, shell)?;
    let dest = output.map(PathBuf::from).unwrap_or_else(|| {
        paths::user_data_dir().join(format!("supertweaker-export.{}", shell.extension()))
    });
    let dest = if dest.is_absolute() {
        dest
    } else {
        env::current_dir()?.join(dest)
    };
    if let Some(parent) = dest.parent() {
        if !parent.as_os_str().is_empty() {
            fs::create_dir_all(parent)?;
        }
    }
    fs::write(&dest, encode_script(&text, shell))?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        if matches!(shell, Shell::Bash | Shell::Zsh) {
            fs::set_permissions(&dest, fs::Permissions::from_mode(0o755))?;
        }
    }
    println!("{}", dest.display());
    Ok(0)
}

#[allow(dead_code)]
fn _keep(_: OsProfile, _: Engine<crate::fake::FakeBackend>, _: io::Stdout, _: &dyn Write) {}
