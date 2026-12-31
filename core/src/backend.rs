use crate::engine::CommandResult;
use crate::error::Result;
use crate::ops::{Op, Snapshot};

pub trait Backend {
    fn capture(&mut self, op: &Op) -> Result<Snapshot>;
    fn apply(&mut self, op: &Op) -> Result<CommandResult>;
    fn restore(&mut self, op: &Op, snapshot: &Snapshot) -> Result<CommandResult>;
    fn status(&mut self, op: &Op) -> Result<CommandResult>;
    fn preview_apply(&self, op: &Op) -> String;
    fn preview_restore(&self, op: &Op, snapshot: Option<&Snapshot>) -> String;
}
