use std::fs;
use std::path::PathBuf;
use std::process::Command;
use supertweaker_core::catalog::Catalog;
use supertweaker_core::engine::open_fake;
use supertweaker_core::export::{encode_script, escape_bat, render, sh_quote, Shell};
use supertweaker_core::helper::parse_helper_args;
use supertweaker_core::ops::Op;
use tempfile::tempdir;

fn repo_root() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..")
}

fn catalog_dir() -> PathBuf {
    repo_root().join("catalog")
}

#[test]
fn catalogs_load_and_validate() {
    for os_name in ["windows", "linux", "macos"] {
        let catalog = Catalog::load(&catalog_dir(), os_name).expect(os_name);
        catalog
            .validate()
            .unwrap_or_else(|e| panic!("{os_name}: {e}"));
        let minimum = if os_name == "macos" {
            250
        } else if os_name == "linux" {
            300
        } else {
            450
        };
        assert!(catalog.tweaks.len() >= minimum);
        let declarative = catalog
            .tweaks
            .values()
            .filter(|t| !t.ops.is_empty() && !t.raw_fallback)
            .count();
        assert!(
            declarative > 50,
            "{os_name}: expected many declarative tweaks, got {declarative}"
        );
    }
}

#[test]
fn dry_run_writes_nothing() {
    let tmp = tempdir().unwrap();
    let data = tmp.path().join("data");
    let mut engine = open_fake(catalog_dir(), data.clone(), "linux", true).unwrap();
    let id = engine
        .catalog
        .tweaks
        .values()
        .find(|t| t.id.contains("gnome") && !t.requires_admin)
        .map(|t| t.id.clone())
        .unwrap();
    let result = engine.apply_one(&id, "apply", true);
    assert_eq!(result.exit_code, 0, "{}", result.stderr);
    assert!(result.dry_run);
    assert!(!data.join("baseline.json").exists());
    assert!(!data.exists() || fs::read_dir(&data).map(|d| d.count()).unwrap_or(0) == 0);
}

#[test]
fn declarative_registry_roundtrip_on_fake_backend() {
    let tmp = tempdir().unwrap();
    let data = tmp.path().join("data");
    let mut engine = open_fake(catalog_dir(), data.clone(), "windows", true).unwrap();
    let tweak = engine
        .catalog
        .tweaks
        .get("win_explorer_show_file_ext")
        .cloned()
        .unwrap();
    assert!(!tweak.ops.is_empty());
    match &tweak.ops[0] {
        Op::Registry { name, value, .. } => {
            assert_eq!(name, "HideFileExt");
            assert_eq!(value, "0");
        }
        other => panic!("expected registry op, got {other:?}"),
    }
    let applied = engine.apply_one(&tweak.id, "apply", false);
    assert_eq!(applied.exit_code, 0, "{}", applied.stderr);
    assert!(data.join("baseline.json").exists());
    let status = engine.apply_one(&tweak.id, "status", false);
    assert_eq!(status.status.as_deref(), Some("applied"));
    let restored = engine.apply_one(&tweak.id, "restore", false);
    assert_eq!(restored.exit_code, 0, "{}", restored.stderr);
    let status = engine.apply_one(&tweak.id, "status", false);
    assert_eq!(status.status.as_deref(), Some("idle"));
}

#[test]
fn missing_registry_value_is_deleted_on_restore() {
    let tmp = tempdir().unwrap();
    let mut engine = open_fake(catalog_dir(), tmp.path().join("data"), "windows", true).unwrap();
    let id = "win_explorer_show_file_ext";
    engine.apply_one(id, "apply", false);
    engine.apply_one(id, "restore", false);
    let backend = engine.backend_mut();
    assert!(backend.registry.is_empty());
}

#[test]
fn corrupt_baseline_is_not_overwritten() {
    let tmp = tempdir().unwrap();
    let data = tmp.path().join("data");
    fs::create_dir_all(&data).unwrap();
    fs::write(data.join("baseline.json"), "{").unwrap();
    let mut engine = open_fake(catalog_dir(), data.clone(), "linux", true).unwrap();
    let id = engine.catalog.tweaks.keys().next().unwrap().clone();
    let result = engine.apply_one(&id, "apply", false);
    assert_ne!(result.exit_code, 0);
    assert_eq!(fs::read_to_string(data.join("baseline.json")).unwrap(), "{");
}

#[test]
fn irreversible_restore_is_rejected() {
    let tmp = tempdir().unwrap();
    let mut engine = open_fake(catalog_dir(), tmp.path().join("data"), "windows", true).unwrap();
    let id = engine
        .catalog
        .tweaks
        .values()
        .find(|t| !t.reversible)
        .map(|t| t.id.clone())
        .unwrap();
    let result = engine.apply_one(&id, "restore", false);
    assert_eq!(result.exit_code, 4);
}

#[test]
fn export_uses_lf_for_shell_and_crlf_bom_for_ps1() {
    let catalog = Catalog::load(&catalog_dir(), "linux").unwrap();
    let tweak = catalog.tweaks.values().next().unwrap().clone();
    let bash = render(&[tweak.clone()], "linux", Shell::Bash).unwrap();
    let bytes = encode_script(&bash, Shell::Bash);
    assert!(!bytes.contains(&b'\r'));
    assert!(bash.starts_with("#!/usr/bin/env bash"));

    let zsh = render(&[tweak], "linux", Shell::Zsh).unwrap();
    assert!(zsh.starts_with("#!/usr/bin/env zsh"));

    let win = Catalog::load(&catalog_dir(), "windows").unwrap();
    let wt = win
        .tweaks
        .get("win_explorer_show_file_ext")
        .unwrap()
        .clone();
    let ps1 = render(&[wt.clone()], "windows", Shell::Ps1).unwrap();
    let encoded = encode_script(&ps1, Shell::Ps1);
    assert_eq!(&encoded[..3], &[0xEF, 0xBB, 0xBF]);
    assert!(encoded.windows(2).any(|w| w == b"\r\n"));
    let escaped =
        supertweaker_core::export::escape_bat("echo %TEMP% & dir | more < in > out ^ bang!");
    assert!(escaped.contains("%%TEMP%%"), "{escaped}");
    assert!(escaped.contains("^&"), "{escaped}");
    assert!(escaped.contains("^|"), "{escaped}");
    assert!(escaped.contains("^<"), "{escaped}");
    assert!(escaped.contains("^>"), "{escaped}");
    assert!(escaped.contains("^^"), "{escaped}");
    assert!(escaped.contains("^!"), "{escaped}");
    assert!(!ps1.contains("supertweaker-baseline-restore"));
    assert!(ps1.contains("$LASTEXITCODE"));

    let own = win.tweaks.get("win_ctx_take_ownership").unwrap().clone();
    let bat = render(&[own], "windows", Shell::Bat).unwrap();
    assert!(bat.contains("%%1") || !bat.contains("%1"));
    assert_eq!(escape_bat("takeown /f \"%1\""), "takeown /f \"%%1\"");
}

#[test]
fn shell_quoting_roundtrip() {
    assert_eq!(sh_quote("a'b"), "'a'\\''b'");
}

#[test]
fn helper_rejects_paths_and_accepts_ids() {
    assert!(parse_helper_args(&["apply".into(), "../etc/passwd".into()]).is_err());
    let ok = parse_helper_args(&[
        "apply".into(),
        "win_explorer_show_file_ext,win_taskbar_align_left".into(),
        "--catalog-hash".into(),
        "abc".into(),
    ])
    .unwrap();
    assert_eq!(ok.0, "apply");
    assert_eq!(ok.1.len(), 2);
    assert_eq!(ok.2.as_deref(), Some("abc"));
}

#[test]
fn cli_version_list_and_export() {
    let bin = env!("CARGO_BIN_EXE_supertweaker");
    let tmp = tempdir().unwrap();
    let version = Command::new(bin).args(["version"]).output().unwrap();
    assert!(version.status.success());
    assert!(String::from_utf8_lossy(&version.stdout).contains("5.0.0"));

    let list = Command::new(bin)
        .args(["--os", "linux", "list", "--query", "inotify"])
        .env("SUPERTWEAKER_CATALOG", catalog_dir())
        .output()
        .unwrap();
    assert!(
        list.status.success(),
        "{}",
        String::from_utf8_lossy(&list.stderr)
    );
    assert!(String::from_utf8_lossy(&list.stdout).contains("linux_sysctl_inotify"));

    let dest = tmp.path().join("out.sh");
    let export = Command::new(bin)
        .args([
            "--os",
            "linux",
            "export",
            "--preset",
            "dev",
            "--out",
            dest.to_str().unwrap(),
            "--shell",
            "bash",
        ])
        .env("SUPERTWEAKER_CATALOG", catalog_dir())
        .output()
        .unwrap();
    assert!(
        export.status.success(),
        "{}",
        String::from_utf8_lossy(&export.stderr)
    );
    let text = fs::read_to_string(&dest).unwrap();
    assert!(text.contains("#!/usr/bin/env bash"));
    assert!(!text.contains('\r'));
}

#[test]
fn cli_dry_run_does_not_write_home() {
    let bin = env!("CARGO_BIN_EXE_supertweaker");
    let tmp = tempdir().unwrap();
    let home = tmp.path().join("home");
    let dry = Command::new(bin)
        .args([
            "--os",
            "linux",
            "--fake",
            "apply",
            "--dry-run",
            "linux_gnome_dark_mode",
        ])
        .env("SUPERTWEAKER_CATALOG", catalog_dir())
        .env("SUPERTWEAKER_HOME", &home)
        .output()
        .unwrap();
    assert!(
        dry.status.success(),
        "{}",
        String::from_utf8_lossy(&dry.stderr)
    );
    assert!(!home.join("baseline.json").exists());
}

#[test]
fn preset_rejects_unknown_verb() {
    let bin = env!("CARGO_BIN_EXE_supertweaker");
    let bad = Command::new(bin)
        .args(["--os", "linux", "preset", "foo", "gaming"])
        .env("SUPERTWEAKER_CATALOG", catalog_dir())
        .output()
        .unwrap();
    assert_eq!(bad.status.code(), Some(2));
}

fn python_bin() -> &'static str {
    if cfg!(windows) {
        "python"
    } else {
        "python3"
    }
}

#[test]
fn large_stdio_does_not_deadlock() {
    let result = supertweaker_core::exec::run_argv(
        python_bin(),
        &[
            "-c",
            "import sys; sys.stdout.write('o'*70000); sys.stderr.write('e'*70000)",
        ],
        std::time::Duration::from_secs(10),
    );
    assert_eq!(result.exit_code, 0, "{}", result.stderr);
    assert_eq!(result.stdout.len(), 70000);
    assert_eq!(result.stderr.len(), 70000);
}

#[test]
fn hung_command_times_out() {
    let result = supertweaker_core::exec::run_argv(
        python_bin(),
        &["-c", "import time; time.sleep(20)"],
        std::time::Duration::from_secs(1),
    );
    assert_eq!(result.exit_code, 124);
}

#[test]
fn values_match_is_exact() {
    use supertweaker_core::engine::values_match;
    assert!(!values_match("0x1", "0"));
    assert!(!values_match("1", "1024"));
    assert!(!values_match("20000", "0"));
    assert!(values_match("0x00000001", "1"));
    assert!(values_match("DisableLastAccess = 1", "1"));
    assert!(values_match("0.80000000000000004", "0.8"));
}

#[test]
fn command_expected_matches_power_scheme_name() {
    use supertweaker_core::engine::command_expected_matches;
    let active = "Power Scheme GUID: 381b4222-f694-41f0-9685-ff5bb260df2e  (Balanced)";
    assert!(!command_expected_matches(active, "Ultimate Performance"));
    assert!(!command_expected_matches(
        active,
        "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
    ));
    let ultimate =
        "Power Scheme GUID: e9a42b02-d5df-448d-aa00-03f14749eb61  (Ultimate Performance)";
    assert!(command_expected_matches(ultimate, "Ultimate Performance"));
}

#[test]
fn raw_baseline_restore_commands_cover_catalog_tweaks() {
    use supertweaker_core::ops::Snapshot;
    use supertweaker_core::raw_restore::restore_commands;
    let snap = Snapshot {
        kind: "command".into(),
        existed: true,
        value: "DisableLastAccess = 2".into(),
        ..Snapshot::default()
    };
    let cmds = restore_commands(
        "fsutil behavior query disablelastaccess",
        "fsutil behavior set disablelastaccess 1",
        &snap,
    );
    assert!(
        cmds.iter().any(|c| c.contains("disablelastaccess 2")),
        "{cmds:?}"
    );

    let missing_scrollback = Snapshot {
        kind: "command".into(),
        existed: false,
        value: String::new(),
        ..Snapshot::default()
    };
    let cmds = restore_commands(
        "PlistBuddy Print ScrollbackLines",
        "PlistBuddy Add ScrollbackLines integer 0",
        &missing_scrollback,
    );
    assert!(
        cmds.iter()
            .any(|c| c.contains("Delete") && c.contains("ScrollbackLines")),
        "{cmds:?}"
    );

    let nvme = Snapshot {
        value: "[mq-deadline] none kyber".into(),
        existed: true,
        ..Snapshot::default()
    };
    let cmds = restore_commands(
        "cat /sys/block/nvme0n1/queue/scheduler",
        "echo none > /sys/block/nvme0n1/queue/scheduler",
        &nvme,
    );
    assert!(cmds.iter().any(|c| c.contains("mq-deadline")), "{cmds:?}");

    for os_name in ["windows", "linux", "macos"] {
        let catalog = Catalog::load(&catalog_dir(), os_name).unwrap();
        let mut raw = 0;
        for tweak in catalog.tweaks.values() {
            if !tweak.raw_fallback {
                continue;
            }
            raw += 1;
            let snap = Snapshot {
                kind: "command".into(),
                existed: true,
                value: tweak.check.clone(),
                ..Snapshot::default()
            };
            let cmds = restore_commands(&tweak.check, &tweak.apply, &snap);
            assert!(
                !tweak.check.is_empty() || !cmds.is_empty() || !tweak.undo.is_empty(),
                "{} has no restore path",
                tweak.id
            );
        }
        assert!(raw > 0, "{os_name} catalog has no raw tweaks to cover");
    }
}

#[test]
fn export_has_no_eval_and_marker_is_idempotent() {
    let catalog = Catalog::load(&catalog_dir(), "linux").unwrap();
    let tweak = catalog
        .tweaks
        .values()
        .find(|t| t.ops.iter().any(|op| matches!(op, Op::MarkerBlock { .. })))
        .cloned()
        .expect("linux marker tweak");
    let bash = render(&[tweak], "linux", Shell::Bash).unwrap();
    assert!(!bash.contains("eval "));
    assert!(bash.contains("save_once"));
    let win = Catalog::load(&catalog_dir(), "windows").unwrap();
    let hosts = win.tweaks.get("win_hosts_telemetry_block").unwrap().clone();
    let ps1 = render(&[hosts.clone()], "windows", Shell::Ps1).unwrap();
    assert!(!ps1.contains("unsupported"));
    let bat = render(&[hosts], "windows", Shell::Bat).unwrap();
    let revert_at = bat.find("goto revert").unwrap();
    let admin_at = bat.find("administrator required").unwrap();
    assert!(admin_at < revert_at);
}

#[test]
fn v3_baseline_without_ops_is_marked_legacy() {
    let tmp = tempdir().unwrap();
    let data = tmp.path().join("data");
    fs::create_dir_all(&data).unwrap();
    fs::write(
        data.join("baseline.json"),
        r#"{"created":"1","protected":true,"tweaks":{"linux_gnome_dark_mode":{"stdout":"false","check":"gsettings get org.gnome.desktop.interface color-scheme"}}}"#,
    )
    .unwrap();
    let loaded = supertweaker_core::baseline::load_if_present(&data, false)
        .unwrap()
        .unwrap();
    assert_eq!(loaded.schema_version, 5);
    assert!(loaded.tweaks["linux_gnome_dark_mode"].legacy);
}

#[test]
fn exported_script_runs_dry() {
    let tmp = tempdir().unwrap();
    if cfg!(windows) {
        let catalog = Catalog::load(&catalog_dir(), "windows").unwrap();
        let tweak = catalog
            .tweaks
            .values()
            .find(|t| !t.requires_admin)
            .cloned()
            .expect("non-admin windows tweak");
        let ps1 = render(&[tweak], "windows", Shell::Ps1).unwrap();
        let script = tmp.path().join("export.ps1");
        fs::write(&script, encode_script(&ps1, Shell::Ps1)).unwrap();
        let output = Command::new("powershell")
            .args([
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                script.to_str().unwrap(),
                "-DryRun",
            ])
            .output()
            .unwrap();
        assert!(
            output.status.success(),
            "stdout: {}\nstderr: {}",
            String::from_utf8_lossy(&output.stdout),
            String::from_utf8_lossy(&output.stderr)
        );
        return;
    }
    let catalog = Catalog::load(&catalog_dir(), "linux").unwrap();
    let tweak = catalog
        .tweaks
        .get("linux_sysctl_inotify")
        .cloned()
        .or_else(|| catalog.tweaks.values().find(|t| !t.requires_admin).cloned());
    let Some(tweak) = tweak else { return };
    let bash = render(&[tweak], "linux", Shell::Bash).unwrap();
    let script = tmp.path().join("export.sh");
    fs::write(&script, bash).unwrap();
    let output = Command::new("bash")
        .args([script.to_str().unwrap(), "apply", "--dry-run"])
        .output()
        .unwrap();
    assert!(
        output.status.success(),
        "stdout: {}\nstderr: {}",
        String::from_utf8_lossy(&output.stdout),
        String::from_utf8_lossy(&output.stderr)
    );
}
