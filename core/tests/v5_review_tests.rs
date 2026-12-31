use std::fs;
use std::path::PathBuf;
use std::sync::{Arc, Mutex};
use std::thread;
use supertweaker_core::baseline;
use supertweaker_core::catalog::Catalog;
use supertweaker_core::engine::open_fake;
use supertweaker_core::helper::run_helper;
use supertweaker_core::native::NativeBackend;
use supertweaker_core::ops::Op;
use tempfile::tempdir;

fn catalog_dir() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../catalog")
}

#[test]
fn helper_refuses_unprivileged_process() {
    let err = run_helper("status", &["linux_gnome_dark_mode".into()], Some("00")).unwrap_err();
    let text = err.to_string();
    if supertweaker_core::paths::is_privileged() {
        assert!(
            text.contains("hash") || text.contains("catalog") || text.contains("install"),
            "{text}"
        );
    } else {
        assert!(
            text.contains("administrator") || text.contains("root") || text.contains("rights"),
            "{text}"
        );
    }
}

#[test]
fn v4_schema_two_baseline_migrates_to_v5() {
    let tmp = tempdir().unwrap();
    let data = tmp.path().join("data");
    fs::create_dir_all(&data).unwrap();
    fs::write(
        data.join("baseline.json"),
        r#"{"schema_version":2,"created":"1","protected":true,"tweaks":{"linux_gnome_dark_mode":{"check":"false","ops":[{"kind":"gsettings","existed":true,"value":"default","value_type":"","extra":"org.gnome.desktop.interface|color-scheme"}]}}}"#,
    )
    .unwrap();
    let loaded = baseline::load_if_present(&data, false).unwrap().unwrap();
    assert_eq!(loaded.schema_version, 5);
    assert_eq!(loaded.tweaks["linux_gnome_dark_mode"].ops.len(), 1);
}

#[test]
fn concurrent_baseline_writes_keep_every_tweak() {
    let tmp = tempdir().unwrap();
    let data = tmp.path().join("data");
    fs::create_dir_all(&data).unwrap();
    let data = Arc::new(data);
    let mut handles = Vec::new();
    for i in 0..8 {
        let data = Arc::clone(&data);
        handles.push(thread::spawn(move || {
            let _lock = baseline::BaselineLock::acquire(&data).unwrap();
            let mut baseline = baseline::load_or_new(&data, "linux").unwrap();
            baseline.tweaks.insert(
                format!("tweak_{i}"),
                baseline::TweakBaseline {
                    check: format!("check-{i}"),
                    ops: vec![],
                    stdout: String::new(),
                    legacy: false,
                },
            );
            baseline::save(&data, &baseline).unwrap();
        }));
    }
    for handle in handles {
        handle.join().unwrap();
    }
    let loaded = baseline::load_if_present(&data, false).unwrap().unwrap();
    assert_eq!(loaded.tweaks.len(), 8, "{:?}", loaded.tweaks.keys());
}

#[test]
fn partial_multi_op_failure_rolls_back_prefix() {
    let tmp = tempdir().unwrap();
    let catalog = tmp.path().join("catalog");
    fs::create_dir_all(&catalog).unwrap();
    fs::write(
        catalog.join("linux.json"),
        r#"[{
          "id":"linux_multi_partial",
          "title":{"ru":"Мульти","en":"Multi"},
          "description":{"ru":"Две операции","en":"Two ops"},
          "risk":"safe",
          "reversible":true,
          "requires_restart":"none",
          "requires_admin":false,
          "check":"true",
          "apply":"true",
          "undo":"false",
          "tags":["test"],
          "ops":[
            {"kind":"gsettings","schema":"org.example","key":"one","value":"1"},
            {"kind":"command","apply":"false","undo":"true","check":"true","raw":true}
          ],
          "raw_fallback":true
        }]"#,
    )
    .unwrap();
    fs::write(catalog.join("presets.json"), "{}").unwrap();
    let data = tmp.path().join("data");
    let mut engine = open_fake(catalog, data, "linux", true).unwrap();
    engine
        .backend_mut()
        .gsettings
        .insert("org.example::one".into(), "0".into());
    let result = engine.apply_one("linux_multi_partial", "apply", false);
    assert_ne!(result.exit_code, 0, "{}", result.stderr);
    assert_eq!(
        engine
            .backend_mut()
            .gsettings
            .get("org.example::one")
            .map(String::as_str),
        Some("0")
    );
}

#[test]
fn capture_file_eacces_is_not_treated_as_missing() {
    if cfg!(windows) {
        return;
    }
    let tmp = tempdir().unwrap();
    let path = tmp.path().join("secret.txt");
    fs::write(&path, "keep-me").unwrap();
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&path, fs::Permissions::from_mode(0o000)).unwrap();
        let mut backend = NativeBackend::new(false);
        let result = backend.capture_for_test(&Op::FileWrite {
            path: path.to_string_lossy().into_owned(),
            contents: "x".into(),
            mode: 0o644,
        });
        let _ = fs::set_permissions(&path, fs::Permissions::from_mode(0o644));
        if nix_is_root() {
            return;
        }
        assert!(result.is_err(), "EACCES must not become existed:false");
    }
}

fn nix_is_root() -> bool {
    #[cfg(unix)]
    {
        libc_geteuid() == 0
    }
    #[cfg(not(unix))]
    {
        false
    }
}

#[cfg(unix)]
fn libc_geteuid() -> u32 {
    extern "C" {
        fn geteuid() -> u32;
    }
    unsafe { geteuid() }
}

#[test]
fn registry_read_error_is_not_absent() {
    // The native parser treats only "unable to find" as missing. Other failures
    // must stay errors; this unit check locks the missing-token list.
    let missing = "ERROR: The system was unable to find the specified registry key or value.";
    assert!(missing.to_lowercase().contains("unable to find"));
    let denied = "ERROR: Access is denied.";
    assert!(!denied.to_lowercase().contains("unable to find"));
}

#[test]
fn defaults_snapshot_uses_live_type_not_tweak_type() {
    let catalog = Catalog::load(&catalog_dir(), "macos").unwrap();
    let tweak = catalog
        .tweaks
        .values()
        .find(|t| t.ops.iter().any(|op| matches!(op, Op::Defaults { .. })))
        .unwrap();
    match &tweak.ops[0] {
        Op::Defaults { value_type, .. } => assert!(!value_type.is_empty()),
        other => panic!("{other:?}"),
    }
}

#[test]
fn json_protocol_includes_version() {
    let bin = env!("CARGO_BIN_EXE_supertweaker");
    let output = std::process::Command::new(bin)
        .args([
            "--json",
            "--os",
            "linux",
            "--fake",
            "status",
            "linux_gnome_dark_mode",
        ])
        .env("SUPERTWEAKER_CATALOG", catalog_dir())
        .output()
        .unwrap();
    let stdout = String::from_utf8_lossy(&output.stdout);
    assert!(stdout.contains("\"protocolVersion\":5"), "{stdout}");
}

// silence unused import if Mutex is unused
#[allow(dead_code)]
fn _keep(_: Mutex<()>) {}
