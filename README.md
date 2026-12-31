# SuperTweaker v4.0

Native desktop suite for Windows, macOS, and Linux. No localhost server, no browser UI, no WebView.

The tweak catalog is data: `catalog/windows.json`, `catalog/macos.json`, `catalog/linux.json`, `catalog/presets.json`. Apply, revert, status, baseline rollback, presets, and script export live in the shared Rust core (`core/`, binary `supertweaker`). The WPF, SwiftUI, and GTK4 apps are thin native shells.

Build the core:

```bash
cargo build --manifest-path core/Cargo.toml --release
```

## Credits

SuperTweaker v3.1 uses ideas and work from **Mark Adderly** ([MarkAdderly/MakuTweaker](https://github.com/MarkAdderly/MakuTweaker), MIT) with the author's personal permission. See `CREDITS.md` and `THIRD_PARTY_LICENSES.md`.

## Run

### Linux (GTK4 + Libadwaita)

```bash
./apps/linux/run.sh
./apps/linux/run.sh list --query inotify
./apps/linux/run.sh export --preset gaming --out ./gaming.sh
```

The GUI refuses to start as root. System tweaks go through `pkexec` and `supertweaker --helper apply id1,id2`, which loads the catalog only from the install location and accepts tweak ids only.

### Windows (C# / .NET 8 / WPF + MicaWPF)

```powershell
dotnet publish apps/windows/SuperTweaker/SuperTweaker.csproj -c Release -r win-x64 --self-contained true -p:PublishSingleFile=true
.\SuperTweaker.exe
.\SuperTweaker.exe list --query nagle
.\SuperTweaker.exe export --preset gaming --shell ps1 --out .\gaming.ps1
```

The app starts as the current user (`asInvoker`). HKLM, services, and `powercfg` run in the elevated core helper (`supertweaker --helper apply id1,id2`). Keep `supertweaker.exe` and `catalog` next to `SuperTweaker.exe`.

### macOS (SwiftUI / AppKit)

```bash
cd apps/macos
swift build -c release
.build/release/SuperTweaker
.build/release/SuperTweaker list --query finder
```

The GUI never runs as root. Privileged commands call `supertweaker --helper` through `osascript` with administrator privileges. Persistent file limits use a LaunchDaemon and `kern.maxfiles`, not `/etc/launchd.conf`.

If a downloaded `.app` is reported as damaged, read `README_IF_NOT_STARTED.txt`.

## CLI

All three apps accept the same verbs:

```text
list [--query Q] [--category C]
show <id>
apply|revert|status [--dry-run] <id>...
preset list|apply|revert <name>
export [--preset name] [--out file] [--shell bash|zsh|ps1|bat] [id...]
version
```

## Catalog

v3.1 extras are merged on top of the v3.0 catalogs:

```bash
python3 tools/merge_v31.py
python3 tests/validate_catalogs.py
python3 tests/test_engine.py
python3 tests/test_cli.py
```

Each OS catalog has at least 305 unique tweaks. v3.1 ships 377 Windows / 359 Linux / 358 macOS. Presets: `quick`, `video`, `gaming`, `streaming`, `audio`, `dev`, `privacy`, `battery`, `clean`.

## Appearance

The default look is native on each OS. Settings can switch to Workshop, Terminal, or High contrast.

## Safety

- Baseline snapshot before the first change; undo restores baseline values.
- `GPU Priority` default is 8. USB/PCIe ASPM keep AC and DC. NTFS last-access and 8dot3 restore the original 0..3 value.
- `AllowTelemetry=1` on Home/Pro. `SystemResponsiveness=10`. `kernel.split_lock_mitigate=0`. `vm.max_map_count=2147483642`.
- UWP removal calls `Remove-AppxPackage` and `Remove-AppxProvisionedPackage`, with a critical-package deny-list.
- `hosts` edits stay inside the SuperTweaker marker block and never delete user `microsoft.com` lines.
- Empty `catch` blocks are not used; operations write a structured execution log.
- Red lines: no UAC/SmartScreen/VBS/Defender/SIP/Gatekeeper/SELinux disable, no pagefile disable, no full Windows Update disable.

## v2 archive

The v2 localhost UI lives in `archive/v2/`. CLI scripts remain in `windows/`, `linux/`, and `macos/`.

---

# SuperTweaker v4.0 (RU)

Нативные приложения: Windows WPF, macOS SwiftUI, Linux GTK4/Libadwaita. Каталог — JSON. Общее ядро на Rust (`supertweaker`) выполняет применение, откат, baseline и экспорт скриптов. GUI остаются тонкими оболочками.

Подборки: видеомонтаж, гейминг, стриминг, студийный звук, разработка, приватность, автономность. Если macOS пишет, что приложение повреждено, откройте `README_IF_NOT_STARTED.txt`.

Благодарность: **Марк Аддерли (Mark Adderly)**, автор [MakuTweaker](https://github.com/MarkAdderly/MakuTweaker). Идеи использованы с личного разрешения автора.
