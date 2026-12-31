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
    if let Ok(override_dir) = env::var("SUPERTWEAKER_HOME") {
        if !override_dir.is_empty() {
            return PathBuf::from(override_dir);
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

pub fn data_dir(privileged: bool) -> PathBuf {
    if privileged {
        system_data_dir()
    } else {
        user_data_dir()
    }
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
    crate::exec::run_argv(
        &crate::exec::windows_system32("net.exe"),
        &["session"],
        std::time::Duration::from_secs(5),
    )
    .exit_code
        == 0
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
