# Catalog audit after PR #6 review

The first v5 pass padded Windows and Linux toward 500. This cleanup removes that padding and records the honest counts.

## Counts

| OS | Before (`22a291f`) | After cleanup | Genuine replacements added | Final |
|---|---:|---:|---:|---:|
| Windows | 501 | 481 | 20 | 501 |
| Linux | 504 | 336 | 46 | 382 |
| macOS | 304 | 297 | 0 | 297 |

Linux stays below 500. The remaining catalog is the honest set that could be sourced from kernel sysctl docs, ArchWiki sysctl notes, and live GNOME settings. No further keys were added just to reach 500.

## Removals by category

Windows, 21 removed before replacements:

- 8 `win_wu_lock_release_*` value variants collapsed into one enum tweak
- 3 semantic duplicates
- 6 no-op Windows defaults
- 1 invented `Audio\ExclusiveMode` key
- 1 wrong `WindowArrangementActive` path
- 1 Win98-era `NoWelcomeScreen` policy

Linux, 168 removed:

- 163 blind `linux_gs_org_*` gsettings dumps, including accessibility toggles, GTK3/GTK4 FileChooser duplicates, Seahorse/PGP keys, no-op `default`/`solid` values, and `org.gnome.desktop.lockdown` entries marked safe
- 4 `.default.` sysctl duplicates of existing `.all.` keys
- 1 `accept_ra` contradiction

macOS, 7 removed:

- 3 `com.apple.Terminal` duplicates
- 2 semantic duplicates
- 1 invented `menuExtrasBluetooth` key
- 1 undocumented `FXEnableSlowMotionAnimation` key

## Metadata

- `source_url` is chosen per tweak family. macOS sysctl entries no longer cite Linux kernel docs.
- `verified_on` is empty until a real verification run.
- `min_os` and `max_os` are filled.
- `ci_status` is `pending` in the catalog. `passed` is recorded only in the CI coverage artifact.
- Non-ru/en locale strings were removed. Runtime falls back to English. Mixed-language strings are not shipped.

## Local Linux loop

`dbus-run-session -- python3 tests/ci_apply_revert.py` on this machine: 105 verified, 0 failed, 276 skipped, 27.6% of tweaks below high. Skipped items need admin, a missing desktop schema, or KDE/PipeWire tools. Windows and macOS loops run in GitHub Actions.
