# SuperTweaker v5 report

| Feature or review item | How verified | Evidence | Status |
|---|---|---|---|
| Catalog cleanup | local cleanup script and linter | `docs/catalog-audit.md` | проверено |
| Windows count | linter | 501 genuine tweaks | проверено |
| Linux count | linter | 382 genuine tweaks, below 500 | проверено |
| macOS count | linter | 297 tweaks | проверено |
| Locale fallback | catalog has only ru/en | `tests/validate_catalogs.py` | проверено |
| Review regressions | `cargo test` | `core/tests/v5_review_tests.rs` | проверено |
| Linux apply/revert loop | local dbus session | `docs/ci-coverage-linux.json` | проверено |
| Windows apply/revert loop | GitHub Actions | pending next CI run | собрано, не проверено |
| macOS apply/revert loop | GitHub Actions | pending next CI run | собрано, не проверено |
| CI screenshots | workflow step | artifacts after CI | собрано, не проверено |
