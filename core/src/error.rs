use std::path::PathBuf;

pub type Result<T> = std::result::Result<T, Error>;

#[derive(Debug, thiserror::Error)]
pub enum Error {
    #[error("{0}")]
    Message(String),
    #[error("unknown tweak id: {0}")]
    UnknownId(String),
    #[error("tweak {0} is not reversible")]
    NotReversible(String),
    #[error("tweak {id} does not apply to this system ({profile})")]
    Gated { id: String, profile: String },
    #[error("tweak {0} uses raw commands without raw_fallback")]
    RawNotAllowed(String),
    #[error("administrator/root rights required for {0}")]
    NeedsAdmin(String),
    #[error("baseline.json is corrupt; copy saved to {0}")]
    CorruptBaseline(PathBuf),
    #[error("catalog: {0}")]
    Catalog(String),
    #[error("helper rejected request: {0}")]
    Helper(String),
    #[error(transparent)]
    Io(#[from] std::io::Error),
    #[error(transparent)]
    Json(#[from] serde_json::Error),
}

impl Error {
    pub fn msg(text: impl Into<String>) -> Self {
        Self::Message(text.into())
    }
}
