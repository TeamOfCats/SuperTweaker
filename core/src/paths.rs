use crate::error::{Error, Result};
use std::env;
use std::path::{Path, PathBuf};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Trust {
    User,
    Privileged,
}

pub fn current_exe_dir() -> PathBuf {
    env::current_exe()
        .ok()
        .and_then(|p| p.parent().map(|d| d.to_path_buf()))
        .unwrap_or_else(|| env::current_dir().unwrap_or_else(|_| PathBuf::from(".")))
}

include!(concat!(env!("OUT_DIR"), "/catalog_hashes.rs"));

pub fn find_catalog_dir(os_name: &str, trust: Trust) -> Result<PathBuf> {
    let file = format!("{os_name}.json");
    let exe = current_exe_dir();
    let mut candidates = vec![exe.join("catalog")];
    if trust == Trust::Privileged {
        // Signed/install layouts only: catalog beside the binary, or the macOS
        // Resources folder. Never walk cwd or an untrusted parent tree.
        candidates.push(exe.join("../Resources/catalog"));
    } else {
        candidates.extend([
            exe.join("../catalog"),
            exe.join("../../catalog"),
            exe.join("../../../catalog"),
            exe.join("../../../../catalog"),
        ]);
    }
    if trust == Trust::User {
        if let Ok(override_dir) = env::var("SUPERTWEAKER_CATALOG") {
            if !override_dir.is_empty() {
                candidates.insert(0, PathBuf::from(override_dir));
            }
        }
        if let Ok(cwd) = env::current_dir() {
            candidates.push(cwd.join("catalog"));
        }
        // Development: walk up from cwd looking for catalog/.
        if let Ok(mut dir) = env::current_dir() {
            for _ in 0..6 {
                candidates.push(dir.join("catalog"));
                if !dir.pop() {
                    break;
                }
            }
        }
    }
    for candidate in candidates {
        if candidate.join(&file).is_file() && candidate.join("presets.json").is_file() {
            if trust == Trust::Privileged {
                verify_privileged_catalog(&candidate, os_name)?;
            }
            return Ok(candidate);
        }
    }
    Err(Error::Catalog(format!(
        "catalog/{file} not found next to the install location"
    )))
}

pub fn helper_catalog_dir(os_name: &str) -> Result<PathBuf> {
    find_catalog_dir(os_name, Trust::Privileged)
}

pub fn user_data_dir() -> PathBuf {
    user_data_dir_for(!is_privileged())
}

fn user_data_dir_for(allow_home_override: bool) -> PathBuf {
    if allow_home_override {
        if let Ok(override_dir) = env::var("SUPERTWEAKER_HOME") {
            if !override_dir.is_empty() {
                return PathBuf::from(override_dir);
            }
        }
    }
    if cfg!(windows) {
        let base = env::var("LOCALAPPDATA").unwrap_or_else(|_| ".".into());
        PathBuf::from(base).join("SuperTweaker")
    } else if cfg!(target_os = "macos") {
        dirs_home().join("Library/Application Support/SuperTweaker")
    } else {
        dirs_home().join(".local/share/supertweaker")
    }
}

pub fn system_data_dir() -> PathBuf {
    if cfg!(windows) {
        let base = env::var("ProgramData").unwrap_or_else(|_| "C:\\ProgramData".into());
        PathBuf::from(base).join("SuperTweaker")
    } else if cfg!(target_os = "macos") {
        PathBuf::from("/Library/Application Support/SuperTweaker")
    } else {
        PathBuf::from("/var/lib/supertweaker")
    }
}

pub fn data_dir(_privileged: bool) -> PathBuf {
    // One baseline per invoking user. The elevated helper must write the same
    // file the GUI later reads, otherwise revert cannot find the snapshot.
    invoking_user_data_dir()
}

pub fn invoking_user_data_dir() -> PathBuf {
    invoking_user_data_dir_for(!is_privileged())
}

pub fn invoking_user_data_dir_for(allow_home_override: bool) -> PathBuf {
    if allow_home_override {
        if let Ok(override_dir) = env::var("SUPERTWEAKER_HOME") {
            if !override_dir.is_empty() {
                return PathBuf::from(override_dir);
            }
        }
    }
    #[cfg(unix)]
    {
        if libc_geteuid() == 0 {
            if let Some(home) = invoking_unix_home() {
                if cfg!(target_os = "macos") {
                    return home.join("Library/Application Support/SuperTweaker");
                }
                return home.join(".local/share/supertweaker");
            }
        }
    }
    user_data_dir_for(allow_home_override)
}

pub fn legacy_system_baseline(data_dir: &Path) -> Option<PathBuf> {
    let system = system_data_dir().join("baseline.json");
    if system.is_file() && system.parent() != Some(data_dir) {
        Some(system)
    } else {
        None
    }
}

pub fn catalog_hash(os_name: &str) -> Result<&'static str> {
    match os_name {
        "windows" => Ok(HASH_WINDOWS_JSON),
        "macos" => Ok(HASH_MACOS_JSON),
        "linux" => Ok(HASH_LINUX_JSON),
        _ => Err(Error::Catalog(format!("unknown os {os_name}"))),
    }
}

pub fn verify_catalog_hash_arg(dir: &Path, os_name: &str, provided: &str) -> Result<()> {
    let expected = catalog_hash(os_name)?;
    if provided != expected {
        return Err(Error::Helper(format!(
            "catalog hash mismatch: helper was given {provided}, embedded hash is {expected}"
        )));
    }
    verify_privileged_catalog(dir, os_name)
}

pub fn verify_privileged_catalog(dir: &Path, os_name: &str) -> Result<()> {
    let file = format!("{os_name}.json");
    let expected = match os_name {
        "windows" => HASH_WINDOWS_JSON,
        "macos" => HASH_MACOS_JSON,
        "linux" => HASH_LINUX_JSON,
        _ => return Err(Error::Catalog(format!("unknown os {os_name}"))),
    };
    check_catalog_file(&dir.join(&file), expected)?;
    check_catalog_file(&dir.join("presets.json"), HASH_PRESETS_JSON)?;
    if catalog_is_untrusted(dir) {
        return Err(Error::Catalog(
            "privileged catalog is writable by non-administrators or is a symlink".into(),
        ));
    }
    Ok(())
}

fn check_catalog_file(path: &Path, expected: &str) -> Result<()> {
    let meta = std::fs::symlink_metadata(path)
        .map_err(|err| Error::Catalog(format!("{}: {err}", path.display())))?;
    if meta.file_type().is_symlink() {
        return Err(Error::Catalog(format!(
            "refusing symlink catalog {}",
            path.display()
        )));
    }
    let bytes = std::fs::read(path)?;
    let actual = crate::sha256::sha256_hex(&bytes);
    if actual != expected {
        return Err(Error::Catalog(format!(
            "catalog hash mismatch for {}",
            path.display()
        )));
    }
    Ok(())
}

fn catalog_is_untrusted(dir: &Path) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let mut current = dir.to_path_buf();
        for _ in 0..8 {
            let Ok(meta) = std::fs::symlink_metadata(&current) else {
                return true;
            };
            if meta.file_type().is_symlink() {
                return true;
            }
            // Group/other write means a non-root user can replace the catalog
            // the helper is about to execute.
            if meta.mode() & 0o022 != 0 {
                return true;
            }
            if !current.pop() {
                break;
            }
        }
        false
    }
    #[cfg(windows)]
    {
        // Hash match is the integrity check on Windows zip installs, which are
        // user-writable by design. A replaced catalog fails the hash above.
        let _ = dir;
        false
    }
    #[cfg(not(any(unix, windows)))]
    {
        let _ = dir;
        false
    }
}

#[cfg(unix)]
fn invoking_unix_home() -> Option<PathBuf> {
    for key in ["PKEXEC_UID", "SUDO_UID"] {
        if let Ok(raw) = env::var(key) {
            if let Ok(uid) = raw.parse::<u32>() {
                if let Some(home) = home_for_uid(uid) {
                    return Some(home);
                }
            }
        }
    }
    if cfg!(target_os = "macos") {
        let out = crate::exec::run_argv(
            "/usr/bin/stat",
            &["-f", "%Su", "/dev/console"],
            std::time::Duration::from_secs(5),
        );
        let user = out.stdout.trim();
        if !user.is_empty() && user != "root" {
            return home_for_user(user);
        }
    }
    None
}

#[cfg(unix)]
fn home_for_uid(uid: u32) -> Option<PathBuf> {
    let text = std::fs::read_to_string("/etc/passwd").ok()?;
    for line in text.lines() {
        let parts: Vec<&str> = line.split(':').collect();
        if parts.len() >= 6 && parts[2] == uid.to_string() {
            return Some(PathBuf::from(parts[5]));
        }
    }
    None
}

#[cfg(unix)]
fn home_for_user(user: &str) -> Option<PathBuf> {
    let text = std::fs::read_to_string("/etc/passwd").ok()?;
    for line in text.lines() {
        let parts: Vec<&str> = line.split(':').collect();
        if parts.len() >= 6 && parts[0] == user {
            return Some(PathBuf::from(parts[5]));
        }
    }
    None
}

pub fn is_privileged() -> bool {
    #[cfg(unix)]
    {
        libc_geteuid() == 0
    }
    #[cfg(windows)]
    {
        windows_is_admin()
    }
    #[cfg(not(any(unix, windows)))]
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

#[cfg(windows)]
fn windows_is_admin() -> bool {
    windows_token_elevated()
}

#[cfg(windows)]
fn windows_token_elevated() -> bool {
    #[repr(C)]
    struct TokenElevation {
        token_is_elevated: u32,
    }
    #[link(name = "advapi32")]
    extern "system" {
        fn OpenProcessToken(process: isize, access: u32, token: *mut isize) -> i32;
        fn GetTokenInformation(
            token: isize,
            class: u32,
            info: *mut TokenElevation,
            len: u32,
            ret: *mut u32,
        ) -> i32;
    }
    #[link(name = "kernel32")]
    extern "system" {
        fn GetCurrentProcess() -> isize;
        fn CloseHandle(handle: isize) -> i32;
    }
    const TOKEN_QUERY: u32 = 0x0008;
    const TOKEN_ELEVATION: u32 = 20;
    unsafe {
        let mut token: isize = 0;
        if OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &mut token) == 0 {
            return false;
        }
        let mut elevation = TokenElevation {
            token_is_elevated: 0,
        };
        let mut ret = 0u32;
        let ok = GetTokenInformation(
            token,
            TOKEN_ELEVATION,
            &mut elevation,
            std::mem::size_of::<TokenElevation>() as u32,
            &mut ret,
        );
        CloseHandle(token);
        ok != 0 && elevation.token_is_elevated != 0
    }
}

fn dirs_home() -> PathBuf {
    env::var("HOME")
        .or_else(|_| env::var("USERPROFILE"))
        .map(PathBuf::from)
        .unwrap_or_else(|_| PathBuf::from("."))
}

pub fn hosts_path(privileged: bool) -> PathBuf {
    if !privileged {
        if let Ok(override_path) = env::var("SUPERTWEAKER_HOSTS") {
            if !override_path.is_empty() {
                return PathBuf::from(override_path);
            }
        }
    }
    if cfg!(windows) {
        let root = env::var("SystemRoot").unwrap_or_else(|_| "C:\\Windows".into());
        PathBuf::from(root).join("System32\\drivers\\etc\\hosts")
    } else {
        PathBuf::from("/etc/hosts")
    }
}

pub fn ensure_dir(path: &Path) -> Result<()> {
    std::fs::create_dir_all(path)?;
    Ok(())
}
