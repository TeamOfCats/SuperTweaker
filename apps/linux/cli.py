#!/usr/bin/env python3
"""SuperTweaker CLI: list, apply, revert, presets, and script export."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from engine import (
    DATA_DIR,
    apply_tweak,
    by_id,
    capture_baseline,
    load_catalog,
    load_presets,
    log_event,
)

VERSION = "3.1.0"


def loc(value, lang: str) -> str:
    if isinstance(value, dict):
        return value.get(lang) or value.get("en") or value.get("ru") or ""
    return str(value or "")


def lang_of(args: argparse.Namespace) -> str:
    return args.lang or os.environ.get("SUPERTWEAKER_LANG", "ru")


def print_tweak(item: dict, lang: str) -> None:
    flags = []
    if item.get("requires_admin"):
        flags.append("admin")
    if item.get("reversible"):
        flags.append("reversible")
    flags.append(item.get("risk") or "safe")
    applies = ",".join(item.get("applies_to") or [])
    print(f"{item['id']}\t{loc(item.get('title'), lang)}\t{item.get('ui_category')}\t{'/'.join(flags)}\t{applies}")


def cmd_list(args: argparse.Namespace) -> int:
    lang = lang_of(args)
    items = load_catalog("linux")
    query = (args.query or "").lower()
    for item in items:
        blob = " ".join(
            [
                item["id"],
                loc(item.get("title"), lang),
                loc(item.get("description"), lang),
                item.get("ui_category") or "",
                " ".join(item.get("tags") or []),
            ]
        ).lower()
        if query and query not in blob:
            continue
        if args.category and item.get("ui_category") != args.category:
            continue
        print_tweak(item, lang)
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    item = by_id("linux").get(args.id)
    if not item:
        print(f"unknown tweak id: {args.id}", file=sys.stderr)
        return 2
    print(json.dumps(item, ensure_ascii=False, indent=2))
    return 0


def run_ids(ids: list[str], op: str, dry_run: bool) -> int:
    catalog = by_id("linux")
    missing = [tid for tid in ids if tid not in catalog]
    if missing:
        print("unknown ids: " + ", ".join(missing), file=sys.stderr)
        return 2
    if op == "apply" and not dry_run:
        capture_baseline(ids, "linux")
    rc = 0
    for tid in ids:
        result = apply_tweak(tid, op, "linux", dry_run=dry_run)
        status = "ok" if result.get("exitCode") == 0 else "fail"
        print(f"{status}\t{tid}\t{result.get('exitCode')}\t{(result.get('stdout') or '').strip()[:200]}")
        if result.get("exitCode") != 0:
            if result.get("stderr"):
                print(result["stderr"], file=sys.stderr)
            rc = 1
    return rc


def cmd_apply(args: argparse.Namespace) -> int:
    return run_ids(args.ids, "apply", args.dry_run)


def cmd_revert(args: argparse.Namespace) -> int:
    return run_ids(args.ids, "restore", args.dry_run)


def cmd_status(args: argparse.Namespace) -> int:
    return run_ids(args.ids, "status", False)


def cmd_preset_list(args: argparse.Namespace) -> int:
    lang = lang_of(args)
    presets = load_presets()
    for pid, preset in presets.items():
        ids = preset.get("tweaks", {}).get("linux") or []
        print(f"{pid}\t{loc(preset.get('title'), lang)}\t{len(ids)}\t{loc(preset.get('summary'), lang)}")
    return 0


def preset_ids(name: str) -> list[str]:
    presets = load_presets()
    if name not in presets:
        raise SystemExit(f"unknown preset: {name}")
    return list(presets[name].get("tweaks", {}).get("linux") or [])


def cmd_preset_apply(args: argparse.Namespace) -> int:
    return run_ids(preset_ids(args.name), "apply", args.dry_run)


def cmd_preset_revert(args: argparse.Namespace) -> int:
    return run_ids(preset_ids(args.name), "restore", args.dry_run)


def collect_export_ids(args: argparse.Namespace) -> list[str]:
    ids: list[str] = []
    if args.preset:
        ids.extend(preset_ids(args.preset))
    if args.ids:
        ids.extend(args.ids)
    # unique, stable
    seen = set()
    out = []
    for tid in ids:
        if tid not in seen:
            seen.add(tid)
            out.append(tid)
    return out


HOSTS_START = "# >>> SuperTweaker v3 START"
HOSTS_END = "# <<< SuperTweaker v3 END"
HOSTS_LINES = (
    HOSTS_START,
    "0.0.0.0 vortex.data.microsoft.com",
    "0.0.0.0 settings-win.data.microsoft.com",
    HOSTS_END,
)


def escape_cmd_percents(command: str) -> str:
    """Double a lone % so cmd.exe does not treat %1 or %% as a batch argument."""
    out: list[str] = []
    i = 0
    while i < len(command):
        if command[i] == "%":
            if i + 1 < len(command) and command[i + 1] == "%":
                out.append("%%")
                i += 2
            else:
                out.append("%%")
                i += 1
        else:
            out.append(command[i])
            i += 1
    return "".join(out)


def bash_hosts_helpers() -> list[str]:
    block = "\\n".join(HOSTS_LINES)
    return [
        "hosts_file=\"${SUPERTWEAKER_HOSTS:-/etc/hosts}\"",
        "hosts_apply() {",
        f"  if grep -Fq '{HOSTS_START}' \"$hosts_file\"; then return 0; fi",
        f"  printf '\\n{block}\\n' >> \"$hosts_file\"",
        "}",
        "hosts_undo() {",
        f"  if ! grep -Fq '{HOSTS_START}' \"$hosts_file\"; then return 0; fi",
        "  local tmp",
        "  tmp=\"$(mktemp)\"",
        f"  awk 'BEGIN{{skip=0}} $0==\"{HOSTS_START}\"{{skip=1; next}} $0==\"{HOSTS_END}\"{{skip=0; next}} skip==0{{print}}' \"$hosts_file\" > \"$tmp\"",
        "  cat \"$tmp\" > \"$hosts_file\"",
        "  rm -f \"$tmp\"",
        "}",
        "restore_nvme_scheduler() {",
        "  local base=\"${SUPERTWEAKER_HOME:-$HOME/.local/share/supertweaker}/baseline.json\"",
        "  if [[ ! -f \"$base\" ]]; then",
        "    echo \"baseline missing; cannot restore NVMe scheduler\" >&2",
        "    return 1",
        "  fi",
        "  local sched",
        "  sched=\"$(python3 - \"$base\" <<'PY'",
        "import json, sys",
        "data = json.load(open(sys.argv[1], encoding='utf-8'))",
        "stdout = ((data.get('tweaks') or {}).get('linux_io_scheduler_none_all_nvme') or {}).get('check') or ''",
        "for token in stdout.replace('[', ' [').replace(']', '] ').split():",
        "    if token.startswith('[') and token.endswith(']'):",
        "        name = token[1:-1]",
        "        if name.replace('-', '').replace('_', '').isalnum():",
        "            print(name)",
        "            raise SystemExit(0)",
        "raise SystemExit(1)",
        "PY",
        ")\" || return 1",
        "  local d",
        "  for d in /sys/block/nvme*n*/queue/scheduler; do",
        "    [ -e \"$d\" ] && echo \"$sched\" > \"$d\"",
        "  done",
        "}",
        "restore_dirty_background() {",
        "  local base=\"${SUPERTWEAKER_HOME:-$HOME/.local/share/supertweaker}/baseline.json\"",
        "  if [[ ! -f \"$base\" ]]; then",
        "    echo \"baseline missing; cannot restore dirty page settings\" >&2",
        "    return 1",
        "  fi",
        "  python3 - \"$base\" <<'PY'",
        "import json, subprocess, sys",
        "data = json.load(open(sys.argv[1], encoding='utf-8'))",
        "stdout = ((data.get('tweaks') or {}).get('linux_sysctl_vm_dirty_background_bytes') or {}).get('check') or ''",
        "lines = [line.strip() for line in stdout.splitlines() if line.strip()]",
        "if len(lines) < 2 or not lines[0].isdigit() or not lines[1].isdigit():",
        "    raise SystemExit('baseline dirty page values missing')",
        "subprocess.check_call(['rm', '-f', '/etc/sysctl.d/99-supertweaker-linux_sysctl_vm_dirty_background_bytes.conf'])",
        "subprocess.check_call(['sysctl', '-w', 'vm.dirty_background_bytes=' + lines[0]])",
        "subprocess.check_call(['sysctl', '-w', 'vm.dirty_background_ratio=' + lines[1]])",
        "PY",
        "}",
        "",
    ]


def exported_command(item: dict, op: str) -> str:
    command = (item.get("apply") if op == "apply" else (item.get("undo") or item.get("restore"))) or "true"
    if command == "supertweaker-hosts-apply":
        return "hosts_apply"
    if command == "supertweaker-hosts-undo":
        return "hosts_undo"
    if command == "supertweaker-baseline-restore" and item.get("id") == "linux_io_scheduler_none_all_nvme":
        return "restore_nvme_scheduler"
    if command == "supertweaker-baseline-restore" and item.get("id") == "linux_sysctl_vm_dirty_background_bytes":
        return "restore_dirty_background"
    if command == "supertweaker-baseline-restore":
        return "echo 'baseline restore needs SuperTweaker baseline.json' >&2; false"
    return command


def render_script(ids: list[str], os_name: str, shell: str) -> str:
    catalog = by_id(os_name)
    missing = [tid for tid in ids if tid not in catalog]
    if missing:
        raise SystemExit("unknown ids: " + ", ".join(missing))
    needs_root = any(catalog[tid].get("requires_admin") for tid in ids)
    if shell in {"bash", "zsh"}:
        interpreter = "zsh" if shell == "zsh" else "bash"
        lines = [
            f"#!/usr/bin/env {interpreter}",
            f"# SuperTweaker {VERSION} export for {os_name}",
            "# Usage: ./supertweaker-export.sh apply|revert [--dry-run]",
            "# This script does not create a snapshot. Save current values before applying.",
            "set -uo pipefail",
            'op="apply"',
            "dry=0",
            'for arg in "$@"; do',
            '  case "$arg" in',
            "    apply|revert) op=\"$arg\" ;;",
            "    --dry-run) dry=1 ;;",
            '    *) echo "usage: $0 apply|revert [--dry-run]" >&2; exit 2 ;;',
            "  esac",
            "done",
            'if [[ "$op" != "apply" && "$op" != "revert" ]]; then',
            '  echo "usage: $0 apply|revert [--dry-run]" >&2',
            "  exit 2",
            "fi",
        ]
        if needs_root:
            lines.append('echo "Warning: some commands need root. This script does not call sudo or pkexec." >&2')
            lines.append('if [[ "$dry" != "1" && "${EUID}" -ne 0 ]]; then echo "Re-run as root: some selected tweaks need administrator rights." >&2; exit 1; fi')
        lines.append("errors=0")
        lines.append("run_cmd() {")
        lines.append('  if [[ "$dry" == "1" ]]; then echo "$1"; return 0; fi')
        lines.append('  bash -lc "$1" || errors=$((errors + 1))')
        lines.append("}")
        lines.append("")
        lines.extend(bash_hosts_helpers())
        lines.append('if [[ "$op" == "apply" ]]; then')
        for tid in ids:
            item = catalog[tid]
            lines.append(f"  # {tid}: {loc(item.get('title'), 'en')}")
            lines.append(f"  run_cmd {json.dumps(exported_command(item, 'apply'))}")
        lines.append("else")
        for tid in reversed(ids):
            item = catalog[tid]
            if item.get("reversible") is False:
                lines.append(f"  echo 'skip irreversible {tid}' >&2")
                continue
            lines.append(f"  # {tid}: {loc(item.get('title'), 'en')}")
            lines.append(f"  run_cmd {json.dumps(exported_command(item, 'restore'))}")
        lines.append("fi")
        lines.append("")
        lines.append('if [[ "$dry" == "1" ]]; then exit 0; fi')
        lines.append('echo "Finished with $errors error(s)."')
        lines.append('if [[ "$errors" -ne 0 ]]; then exit 1; fi')
        return "\n".join(lines) + "\n"
    if shell in {"ps1", "powershell"}:
        lines = [
            f"# SuperTweaker {VERSION} export for {os_name}",
            "# Usage: powershell -File .\\supertweaker-export.ps1 [-Revert] [-DryRun]",
            "# This script does not create a snapshot. Run it from an elevated prompt when a tweak needs administrator rights.",
            "param([switch]$Revert, [switch]$DryRun)",
            "$ErrorActionPreference = 'Continue'",
            "$errors = 0",
            "function Invoke-St([string]$Command) {",
            "  if ($DryRun) { Write-Output $Command; return }",
            "  if ($Command -like 'powershell*') { Invoke-Expression $Command } else { cmd.exe /c $Command }",
            "  if ($LASTEXITCODE -ne 0) { $script:errors++ }",
            "}",
            "",
        ]
        if needs_root:
            lines.insert(0, "#Requires -RunAsAdministrator")
        lines.append("if (-not $Revert) {")
        for tid in ids:
            item = catalog[tid]
            lines.append(f"  # {tid}: {loc(item.get('title'), 'en')}")
            lines.append(f"  Invoke-St {ps_quote(windows_export_command(item, 'apply'))}")
        lines.append("} else {")
        for tid in reversed(ids):
            item = catalog[tid]
            if item.get("reversible") is False:
                lines.append(f"  Write-Output 'skip irreversible {tid}'")
                continue
            lines.append(f"  # {tid}: {loc(item.get('title'), 'en')}")
            lines.append(f"  Invoke-St {ps_quote(windows_export_command(item, 'restore'))}")
        lines.append("}")
        lines.append("")
        lines.append("if (-not $DryRun) { Write-Output \"Finished with $errors error(s).\" }")
        lines.append("if ($errors -ne 0) { exit 1 }")
        return "\n".join(lines) + "\n"
    lines = [
        "@echo off",
        f"rem SuperTweaker {VERSION} export for {os_name}",
        "rem Usage: supertweaker-export.bat apply|revert [--dry-run]",
        "rem This script does not create a snapshot. Run it as administrator when a tweak needs it.",
        "setlocal EnableDelayedExpansion",
        "set OP=apply",
        "set DRY=0",
        "set ERR=0",
        'if /i "%~1"=="revert" set OP=revert',
        'if /i "%~1"=="--dry-run" set DRY=1',
        'if /i "%~2"=="--dry-run" set DRY=1',
        'if /i "%~2"=="revert" set OP=revert',
        "net session >nul 2>&1",
        'if errorlevel 1 if "%DRY%"=="0" echo Warning: not running as administrator.>&2',
        'if /i not "%~1"=="" if /i not "%~1"=="apply" if /i not "%~1"=="revert" if /i not "%~1"=="--dry-run" (',
        "  echo usage: %~nx0 apply^|revert [--dry-run]",
        "  exit /b 2",
        ")",
        "",
    ]
    lines.append('if /i "%OP%"=="apply" (')
    for tid in ids:
        item = catalog[tid]
        apply = escape_cmd_percents(windows_export_command(item, "apply"))
        lines.append(f"  rem {tid}")
        lines.append('  if "%DRY%"=="1" (echo ' + bat_echo(apply) + ") else (")
        lines.append("    " + apply)
        lines.append("    if errorlevel 1 set /a ERR+=1")
        lines.append("  )")
    lines.append(") else (")
    for tid in reversed(ids):
        item = catalog[tid]
        if item.get("reversible") is False:
            lines.append(f"  rem skip irreversible {tid}")
            continue
        undo = escape_cmd_percents(windows_export_command(item, "restore"))
        lines.append(f"  rem {tid}")
        lines.append('  if "%DRY%"=="1" (echo ' + bat_echo(undo) + ") else (")
        lines.append("    " + undo)
        lines.append("    if errorlevel 1 set /a ERR+=1")
        lines.append("  )")
    lines.append(")")
    lines.append("")
    lines.append('if "%DRY%"=="0" echo Finished with %ERR% error(s).')
    lines.append("if not \"%ERR%\"==\"0\" exit /b 1")
    lines.append("exit /b 0")
    return "\n".join(lines) + "\n"


def ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def bat_echo(command: str) -> str:
    return command.replace("^", "^^").replace("&", "^&").replace("|", "^|").replace("<", "^<").replace(">", "^>")


def windows_export_command(item: dict, op: str) -> str:
    command = (item.get("apply") if op == "apply" else (item.get("undo") or item.get("restore"))) or "rem missing"
    tweak_id = item.get("id") or ""
    if command == "supertweaker-hosts-apply":
        return (
            "powershell -NoProfile -Command \""
            "$p=Join-Path $env:SystemRoot 'System32\\drivers\\etc\\hosts'; "
            "$t=Get-Content -Raw $p; "
            f"if ($t -notmatch 'SuperTweaker v3 START') {{ Add-Content $p \\\"`r`n{HOSTS_START}`r`n0.0.0.0 vortex.data.microsoft.com`r`n0.0.0.0 settings-win.data.microsoft.com`r`n{HOSTS_END}\\\" }}\""
        )
    if command == "supertweaker-hosts-undo":
        return (
            "powershell -NoProfile -Command \""
            "$p=Join-Path $env:SystemRoot 'System32\\drivers\\etc\\hosts'; "
            "$lines=Get-Content $p; $skip=$false; $out=@(); "
            f"foreach ($line in $lines) {{ if ($line.Trim() -eq '{HOSTS_START}') {{ $skip=$true; continue }}; "
            f"if ($line.Trim() -eq '{HOSTS_END}') {{ $skip=$false; continue }}; if (-not $skip) {{ $out += $line }} }}; "
            "Set-Content -Path $p -Value $out\""
        )
    if command == "supertweaker-baseline-restore":
        return windows_baseline_restore(tweak_id, item.get("apply") or "")
    return command


def windows_baseline_restore(tweak_id: str, apply: str) -> str:
    base = "%LOCALAPPDATA%\\SuperTweaker\\baseline.json"
    if tweak_id == "win_perf_disable_ntfs_last_access":
        return (
            "powershell -NoProfile -Command \""
            f"$b=Get-Content -Raw '{base}' | ConvertFrom-Json; "
            f"$s=[string]$b.tweaks.'{tweak_id}'.stdout; "
            "$v=2; if ($s -match 'DisableLastAccess\\s*=\\s*(\\d+)') {{ $v=[int]$Matches[1] }}; "
            "fsutil behavior set disablelastaccess $v\""
        )
    if tweak_id == "win_perf_disable_8dot3_names":
        return (
            "powershell -NoProfile -Command \""
            f"$b=Get-Content -Raw '{base}' | ConvertFrom-Json; "
            f"$s=[string]$b.tweaks.'{tweak_id}'.stdout; "
            "$v=2; if ($s -match 'Disable8dot3\\s*=\\s*(\\d+)') {{ $v=[int]$Matches[1] }}; "
            "fsutil behavior set disable8dot3 $v\""
        )
    if tweak_id in {"win_power_usb_selective_suspend_off", "win_power_pci_aspm_off"}:
        return (
            "powershell -NoProfile -Command \""
            f"$b=Get-Content -Raw '{base}' | ConvertFrom-Json; "
            f"$s=[string]$b.tweaks.'{tweak_id}'.stdout; "
            "$ac=1; $dc=1; "
            "if ($s -match 'Current AC Power Setting Index:\\s*(0x[0-9a-fA-F]+|\\d+)') {{ $ac=[Convert]::ToInt32($Matches[1], $(if ($Matches[1] -like '0x*') {{16}} else {{10}})) }}; "
            "if ($s -match 'Current DC Power Setting Index:\\s*(0x[0-9a-fA-F]+|\\d+)') {{ $dc=[Convert]::ToInt32($Matches[1], $(if ($Matches[1] -like '0x*') {{16}} else {{10}})) }}; "
            f"$cmd='{apply}'.Replace(' 0 && powercfg /setdcvalueindex', (' ' + $ac + ' && powercfg /setdcvalueindex')).Replace(' 0 && powercfg /setactive', (' ' + $dc + ' && powercfg /setactive')); "
            "cmd.exe /c $cmd\""
        )
    return "echo baseline restore is not implemented for this tweak & exit /b 1"


def cmd_export(args: argparse.Namespace) -> int:
    ids = collect_export_ids(args)
    if not ids:
        print("nothing to export: pass --preset and/or tweak ids", file=sys.stderr)
        return 2
    shell = args.shell
    text = render_script(ids, "linux", shell)
    dest = Path(args.out) if args.out else DATA_DIR / f"supertweaker-export.{ 'ps1' if shell in {'ps1','powershell'} else 'bat' if shell=='bat' else 'sh'}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.suffix.lower() == ".ps1":
        dest.write_bytes(b"\xef\xbb\xbf" + text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    elif dest.suffix.lower() == ".bat":
        dest.write_bytes(text.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))
    else:
        dest.write_bytes(text.replace("\r\n", "\n").encode("utf-8"))
    if dest.suffix == ".sh":
        dest.chmod(dest.stat().st_mode | 0o111)
    log_event({"op": "export-script", "exitCode": 0, "stdout": str(dest), "count": len(ids)})
    print(dest)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="supertweaker", description="SuperTweaker 3.1 CLI")
    parser.add_argument("--lang", choices=["ru", "en"])
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List tweaks")
    p_list.add_argument("--query", "-q")
    p_list.add_argument("--category", "-c")
    p_list.set_defaults(func=cmd_list)

    p_show = sub.add_parser("show", help="Show one tweak as JSON")
    p_show.add_argument("id")
    p_show.set_defaults(func=cmd_show)

    p_apply = sub.add_parser("apply", help="Apply tweak ids")
    p_apply.add_argument("ids", nargs="+")
    p_apply.add_argument("--dry-run", action="store_true")
    p_apply.set_defaults(func=cmd_apply)

    p_revert = sub.add_parser("revert", help="Revert tweak ids")
    p_revert.add_argument("ids", nargs="+")
    p_revert.add_argument("--dry-run", action="store_true")
    p_revert.set_defaults(func=cmd_revert)

    p_status = sub.add_parser("status", help="Run check commands")
    p_status.add_argument("ids", nargs="+")
    p_status.set_defaults(func=cmd_status)

    p_preset = sub.add_parser("preset", help="Preset commands")
    preset_sub = p_preset.add_subparsers(dest="preset_cmd", required=True)
    p_pl = preset_sub.add_parser("list")
    p_pl.set_defaults(func=cmd_preset_list)
    p_pa = preset_sub.add_parser("apply")
    p_pa.add_argument("name")
    p_pa.add_argument("--dry-run", action="store_true")
    p_pa.set_defaults(func=cmd_preset_apply)
    p_pr = preset_sub.add_parser("revert")
    p_pr.add_argument("name")
    p_pr.add_argument("--dry-run", action="store_true")
    p_pr.set_defaults(func=cmd_preset_revert)

    p_export = sub.add_parser("export", help="Export a standalone script")
    p_export.add_argument("ids", nargs="*")
    p_export.add_argument("--preset")
    p_export.add_argument("--out")
    p_export.add_argument("--shell", choices=["bash", "zsh", "ps1", "powershell", "bat"], default="bash")
    p_export.set_defaults(func=cmd_export)

    p_ver = sub.add_parser("version")
    p_ver.set_defaults(func=lambda _args: print(VERSION) or 0)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
