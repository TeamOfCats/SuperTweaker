//! Shared SuperTweaker v5 core.
//!
//! Catalog loading, OS gating, declarative apply/revert, baseline rollback,
//! script export, and the elevated helper live here. Native GUIs stay thin.

pub mod backend;
pub mod baseline;
pub mod catalog;
pub mod cli;
pub mod engine;
pub mod error;
pub mod exec;
pub mod export;
pub mod fake;
pub mod helper;
pub mod i18n;
pub mod native;
pub mod ops;
pub mod osinfo;
pub mod paths;
pub mod raw_restore;
pub mod sha256;

pub use catalog::{Catalog, Preset, Tweak};
pub use engine::{CommandResult, Engine, EngineOptions};
pub use error::{Error, Result};
pub use osinfo::OsProfile;

pub const VERSION: &str = "5.0.0";
pub const PROTOCOL_VERSION: u32 = 5;
pub const HOSTS_START: &str = "# >>> SuperTweaker v3 START";
pub const HOSTS_END: &str = "# <<< SuperTweaker v3 END";
