# Review closure against main `fd213a5`

Status is relative to current `main` before this branch, then the v5 work.

| Item | Status on main | This branch | Test |
|---|---|---|---|
| pr5 H1 raw baseline restore | closed in `649b0ec` | covers every raw catalog tweak | `raw_baseline_restore_commands_cover_catalog_tweaks` |
| pr5 H2 export baseline | closed in `649b0ec` | kept | `export_has_no_eval_and_marker_is_idempotent` |
| pr5 H3 marker export | closed in `649b0ec` | kept | `export_has_no_eval_and_marker_is_idempotent` |
| pr5 H4 eval in shell export | closed in `649b0ec` | kept | `export_has_no_eval_and_marker_is_idempotent` |
| pr5 H5 split baseline | closed in `649b0ec` | privileged helper ignores `SUPERTWEAKER_HOME` | `privileged_helper_ignores_supertweaker_home` |
| pr5 H6 helper catalog trust | closed in `649b0ec` | hash arg added | `helper_refuses_unprivileged_process` |
| pr5 H7 PATH lookup | closed in `649b0ec` | kept | CoreClient finds beside-app binary |
| pr5 H8 Windows build | closed in `649b0ec` | kept | `osinfo` reads CurrentBuildNumber |
| pr5 H9 macOS tags | closed in `649b0ec` | kept | numeric macOS range |
| pr5 M1 baseline migration | partial (`schema 2`) | schema 5 + v3/v4 migrate | `v3_baseline_without_ops_is_marked_legacy`, `v4_schema_two_baseline_migrates_to_v5` |
| pr5 M2 RMW lock | closed in `649b0ec` | kept | `concurrent_baseline_writes_keep_every_tweak` |
| pr5 M3 defaults type | closed in `649b0ec` | test calls `native::defaults_type_token` | `defaults_snapshot_uses_live_type_not_tweak_type` |
| pr5 M4 registry read error | closed in `649b0ec` | test calls `native::registry_missing`; empty stderr is not missing | `registry_read_error_is_not_absent` |
| pr5 M5 reg delete missing | closed in `649b0ec` | kept | `missing_registry_value_is_deleted_on_restore` |
| pr5 M6 service locale | closed in `649b0ec` | kept | START_TYPE numeric parse |
| pr5 M7 file mode/EACCES | closed in `649b0ec` | kept | `capture_file_eacces_is_not_treated_as_missing` |
| pr5 M8 conflicts/manual_only | closed in `649b0ec` | kept | engine checks |
| pr5 M9 restore point | open | not added as a system restore API | baseline remains the snapshot |
| pr5 M10 raw_fallback UI | partial | CLI still prints raw/declarative | `cli_version_list_and_export` |
| pr5 M11 gsettings read error | closed in `649b0ec` | kept | capture_gsettings errors |
| pr5 M12 bat revert admin | closed in `649b0ec` | `.bat` uses `fltmc` | exported bat admin check |
| pr5 M13 escape_bat | closed in `649b0ec` | escapes `%VAR%` and `& | < > ^ !` | `export_uses_lf_for_shell_and_crlf_bom_for_ps1` |
| pr5 M14 partial rollback | closed in `649b0ec` | kept | `partial_multi_op_failure_rolls_back_prefix` |
| colider C1 JSON case | closed in `649b0ec` | kept | `CoreClientJsonTests` |
| colider C2 MarkerBlock restore | closed in `649b0ec` | kept | restore_marker |
| colider C3 windows_build | closed in `649b0ec` | kept | CurrentBuildNumber |
| colider C4 PATH/env | closed in `649b0ec` | helper hash required | helper tests |
| colider C5 run.sh helper | closed in `649b0ec` | kept | `test_run_sh_helper_and_cli_flags` |
| colider H1 values_match | closed in `649b0ec` | kept | `values_match_is_exact` |
| colider H2 baseline race/migration | partial | schema 5 | migration tests |
| colider H3 partial rollback | closed in `649b0ec` | kept | `partial_multi_op_failure_rolls_back_prefix` |
| colider H4 service restore | closed in `649b0ec` | Windows restores start type, delayed-auto, and running/stopped | `restore_service` |
| colider H5 capture_file EACCES | closed in `649b0ec` | kept | `capture_file_eacces_is_not_treated_as_missing` |
| colider H6 bat quotes / marker | closed in `649b0ec` | kept | export tests |
| colider H7 net session admin | closed in `649b0ec` | kept | token elevation |
| colider H8 pipe deadlock | Windows closed; macOS open | macOS reads stdout/stderr concurrently | CoreClient.swift |
| colider H9 blocking UI / mac restore | partial | restore already splits admin ids | GUI still needs more async work |
| colider H10 run_helper privilege | closed in `649b0ec` | kept | `helper_refuses_unprivileged_process` |
| colider M1 protocol | open | protocolVersion 5 + JSON errors | `json_protocol_includes_version` |
| colider M2 defaults array / abs paths | partial | defaults array/dict flags added | native.rs |
| colider M3 dry-run quarantine | closed in `649b0ec` | kept | dry-run tests |
| colider M4 osascript quoting | closed in `649b0ec` | kept | appleQuote |
| colider M5 raw tweaks | open | new tweaks are declarative | catalog linter |
| colider M6 CI clippy | closed | kept | validate job |
| colider M7 old engines | open | legacy engines still in tree | not removed |
| Graysi Linux export preset | open | wired | `export_preset_script` button |
| Graysi macOS language names | open | native names | settings picker |
| Graysi Windows MessageBox | open | replaced with custom dialogs and `?` popover | `Dialogs.cs` |
| Graysi snapshot screen | partial | date, contents, restore from snapshot ids, delete, protected | backups pages |
| CI apply/revert loop | open | added `tests/ci_apply_revert.py` | coverage artifacts per OS |

Mandatory items from the v5 prompt are covered by the tests named above.
