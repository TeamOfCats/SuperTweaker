use crate::error::{Error, Result};
use crate::ops::Snapshot;
use crate::paths;
use fs2::FileExt;
use serde::{Deserialize, Serialize};
use serde_json::Value;
use std::collections::BTreeMap;
use std::fs::{self, File, OpenOptions};
use std::io::Write;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

pub const SCHEMA_VERSION: u32 = 5;

#[derive(Debug, Clone, Serialize, Deserialize, Default)]
pub struct TweakBaseline {
    #[serde(default)]
    pub check: String,
    #[serde(default)]
    pub ops: Vec<Snapshot>,
    /// v3 stored the pre-apply check output here.
    #[serde(default)]
    pub stdout: String,
    #[serde(default)]
    pub legacy: bool,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Baseline {
    #[serde(default = "schema_v2")]
    pub schema_version: u32,
    pub created: String,
    #[serde(default)]
    pub os: String,
    #[serde(default)]
    pub protected: bool,
    #[serde(default)]
    pub tweaks: BTreeMap<String, TweakBaseline>,
}

fn schema_v2() -> u32 {
    SCHEMA_VERSION
}

pub fn baseline_path(data_dir: &Path) -> PathBuf {
    data_dir.join("baseline.json")
}

pub struct BaselineLock {
    file: File,
}

impl BaselineLock {
    pub fn acquire(data_dir: &Path) -> Result<Self> {
        paths::ensure_dir(data_dir)?;
        let file = OpenOptions::new()
            .create(true)
            .truncate(false)
            .read(true)
            .write(true)
            .open(data_dir.join("baseline.lock"))?;
        file.lock_exclusive()?;
        Ok(Self { file })
    }
}

impl Drop for BaselineLock {
    fn drop(&mut self) {
        let _ = FileExt::unlock(&self.file);
    }
}

pub fn load_if_present(data_dir: &Path, quarantine: bool) -> Result<Option<Baseline>> {
    let path = baseline_path(data_dir);
    if !path.exists() {
        return Ok(None);
    }
    match fs::read_to_string(&path) {
        Ok(text) => match parse_baseline(&text) {
            Ok(value) => Ok(Some(value)),
            Err(_) => {
                if quarantine {
                    let corrupt = corrupt_copy(&path)?;
                    Err(Error::CorruptBaseline(corrupt))
                } else {
                    Err(Error::msg("baseline is corrupt"))
                }
            }
        },
        Err(err) => Err(err.into()),
    }
}

pub fn load_or_new(data_dir: &Path, os_name: &str) -> Result<Baseline> {
    match load_if_present(data_dir, true)? {
        Some(existing) => Ok(existing),
        None => Ok(Baseline {
            schema_version: SCHEMA_VERSION,
            created: now_stamp(),
            os: os_name.to_string(),
            protected: true,
            tweaks: BTreeMap::new(),
        }),
    }
}

pub fn save(data_dir: &Path, baseline: &Baseline) -> Result<()> {
    paths::ensure_dir(data_dir)?;
    let mut to_write = baseline.clone();
    to_write.schema_version = SCHEMA_VERSION;
    write_atomic(
        &baseline_path(data_dir),
        &serde_json::to_vec_pretty(&to_write)?,
    )
}

fn parse_baseline(text: &str) -> Result<Baseline> {
    let value: Value = serde_json::from_str(text)?;
    let mut baseline: Baseline = serde_json::from_value(value.clone())?;
    let version = value
        .get("schema_version")
        .and_then(|v| v.as_u64())
        .unwrap_or(0);
    if version < SCHEMA_VERSION as u64 {
        migrate_legacy(&mut baseline, version);
    }
    Ok(baseline)
}

fn migrate_legacy(baseline: &mut Baseline, from_version: u64) {
    // v3 files have no schema_version and store stdout/check without ops.
    // v4 files used schema_version 2. Both migrate to schema 5.
    let _ = from_version;
    baseline.schema_version = SCHEMA_VERSION;
    for entry in baseline.tweaks.values_mut() {
        if entry.ops.is_empty() {
            entry.legacy = true;
            if entry.stdout.is_empty() {
                entry.stdout = entry.check.clone();
            }
        }
    }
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
    let write = (|| -> Result<()> {
        let mut file = File::create(&tmp)?;
        file.write_all(bytes)?;
        file.write_all(b"\n")?;
        file.sync_all()?;
        fs::rename(&tmp, path)?;
        Ok(())
    })();
    if write.is_err() {
        let _ = fs::remove_file(&tmp);
    }
    write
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
