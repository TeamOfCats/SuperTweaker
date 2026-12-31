# SuperTweaker v5.0

Native desktop suite for Windows, macOS, and Linux, plus a Rust/Slint edition. No localhost server, no browser UI, no WebView.

The tweak catalog is data: `catalog/windows.json`, `catalog/macos.json`, `catalog/linux.json`, `catalog/presets.json`. Apply, revert, status, baseline rollback, presets, and script export live in the shared Rust core (`core/`, binary `supertweaker`). The WPF, SwiftUI, GTK4, and Slint apps are clients of that core.

Honest catalog counts in this tree: **Windows 501**, **Linux 382**, **macOS 297**. Windows meets the owner target of 500 genuine tweaks. Linux does not: the padded `linux_gs_org_*` dump was removed, and only documented replacements were added. See `docs/catalog-audit.md`.

Build the core:

```bash
cargo build --manifest-path core/Cargo.toml --release
```

Build the Rust edition (needs Rust 1.89+):

```bash
cargo build --manifest-path apps/rust/Cargo.toml --release
```

## Credits

SuperTweaker uses ideas and work from **Mark Adderly** ([MarkAdderly/MakuTweaker](https://github.com/MarkAdderly/MakuTweaker), MIT) with the author's personal permission. See `CREDITS.md` and `THIRD_PARTY_LICENSES.md`.

## Editions

- **Native edition:** WPF on Windows, SwiftUI on macOS, GTK4/Libadwaita on Linux.
- **Rust edition:** Slint GUI in `apps/rust`, same core, same catalog, same helper.

The GUI never runs as administrator. Privileged batches go through `supertweaker --helper` with a catalog SHA-256.

## Languages

Interface and tweak names: Русский, English, Беларуская, Українська, ქართული, Қазақша, Lietuvių, Eesti, Polski, Монгол, 简体中文. Russian is the default. Descriptions are proofread in Russian and English; the other languages are beta.

## Run

### Linux (GTK4 + Libadwaita)

```bash
./apps/linux/run.sh
./apps/linux/run.sh list --query inotify
./apps/linux/run.sh export --preset gaming --out ./gaming.sh
```

### Windows (C# / .NET 8 / WPF + MicaWPF)

```powershell
dotnet publish apps/windows/SuperTweaker/SuperTweaker.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true
.\SuperTweaker.exe
```

### macOS (SwiftUI / AppKit)

```bash
cd apps/macos
swift build -c release
.build/release/SuperTweaker
```

If a downloaded `.app` is reported as damaged, read `README_IF_NOT_STARTED.txt`.

## CLI

```text
list [--query Q] [--category C]
show <id>
apply|revert|status [--dry-run] <id>...
preset list|apply|revert <name>
export [--preset name] [--out file] [--shell bash|zsh|ps1|bat] [id...]
catalog-hash
version
```

## Catalog

```bash
python3 tests/validate_catalogs.py
python3 tests/test_cli.py
```

Presets: `quick`, `video`, `gaming`, `streaming`, `audio`, `dev`, `privacy`, `battery`, `clean`, `oldpc`.

## Appearance

First-run and Settings: mode Simple / Expert, look Native / Compact / High contrast, theme light / dark / system.

## Safety

- Baseline snapshot before the first change; undo restores baseline values.
- High-risk and manual-only tweaks stay hidden unless requested.
- Red lines: no UAC/SmartScreen/VBS/Defender/SIP/Gatekeeper/SELinux disable.

## v2 archive

The v2 localhost UI lives in `archive/v2/`. CLI scripts remain in `windows/`, `linux/`, and `macos/`.
