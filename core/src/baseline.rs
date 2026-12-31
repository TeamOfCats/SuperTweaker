use crate::error::{Error, Result};
use crate::ops::Snapshot;
use crate::paths;
use fs2::FileExt;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct TweakBaseline {
    #[serde(default)]
    pub check: String,
    #[serde(default)]
    pub ops: Vec<Snapshot>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Baseline {
    pub created: String,
    #[serde(default)]
    pub os: String,
    #[serde(default)]
    pub protected: bool,
    #[serde(default)]
    pub tweaks: BTreeMap<String, TweakBaseline>,
}

pub fn baseline_path(data_dir: &Path) -> PathBuf {
    data_dir.join("baseline.json")
}

pub fn load_if_present(data_dir: &Path) -> Result<Option<Baseline>> {
    let path = baseline_path(data_dir);
    if !path.exists() {
        return Ok(None);
    }
    match fs::read_to_string(&path) {
        Ok(text) => match serde_json::from_str(&text) {
            Ok(value) => Ok(Some(value)),
            Err(_) => {
                let corrupt = corrupt_copy(&path)?;
                Err(Error::CorruptBaseline(corrupt))
            }
        },
        Err(err) => Err(err.into()),
    }
}

pub fn load_or_new(data_dir: &Path, os_name: &str) -> Result<Baseline> {
    match load_if_present(data_dir)? {
        Some(existing) => Ok(existing),
        None => Ok(Baseline {
            created: now_stamp(),
            os: os_name.to_string(),
            protected: true,
            tweaks: BTreeMap::new(),
        }),
    }
}

pub fn save(data_dir: &Path, baseline: &Baseline) -> Result<()> {
    paths::ensure_dir(data_dir)?;
    let lock_path = data_dir.join("baseline.lock");
    let lock = OpenOptions::new()
        .create(true)
        .read(true)
        .write(true)
        .open(&lock_path)?;
    lock.lock_exclusive()?;
    let result = write_atomic(
        &baseline_path(data_dir),
        &serde_json::to_vec_pretty(baseline)?,
    );
    let _ = lock.unlock();
    result
}

fn write_atomic(path: &Path, bytes: &[u8]) -> Result<()> {
    let tmp = path.with_extension(format!(
        "tmp-{}-{}",
        std::process::id(),
        SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .map(|d| d.as_nanos())
            .unwrap_or(0)
    ));
    {
        let mut file = File::create(&tmp)?;
        file.write_all(bytes)?;
        file.write_all(b"\n")?;
        file.sync_all()?;
    }
    fs::rename(&tmp, path)?;
    Ok(())
}

fn corrupt_copy(path: &Path) -> Result<PathBuf> {
    let stamp = now_stamp().replace([':', '-'], "");
    let dest = path.with_file_name(format!("baseline.corrupt-{stamp}.json"));
    fs::copy(path, &dest)?;
    Ok(dest)
}

fn now_stamp() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0);
    format!("{secs}")
}
