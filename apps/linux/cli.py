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
    if op != "status":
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


def render_script(ids: list[str], os_name: str, shell: str) -> str:
    catalog = by_id(os_name)
    missing = [tid for tid in ids if tid not in catalog]
    if missing:
        raise SystemExit("unknown ids: " + ", ".join(missing))
    if shell in {"bash", "zsh"}:
        lines = [
            "#!/usr/bin/env bash",
            f"# SuperTweaker {VERSION} export for {os_name}",
            "# Usage: ./supertweaker-export.sh apply|revert",
            "set -euo pipefail",
            'op="${1:-apply}"',
            'if [[ "$op" != "apply" && "$op" != "revert" ]]; then',
            '  echo "usage: $0 apply|revert" >&2',
            "  exit 2",
            "fi",
            "",
        ]
        for tid in ids:
            item = catalog[tid]
            title = loc(item.get("title"), "en")
            lines.append(f"# {tid}: {title}")
            apply = item.get("apply") or "true"
            undo = item.get("undo") or item.get("restore") or "true"
            if apply.startswith("supertweaker-"):
                lines.append(f'echo "skip engine-only tweak {tid}" >&2')
                continue
            lines.append('if [[ "$op" == "apply" ]]; then')
            lines.append(f"  {apply}")
            lines.append("else")
            lines.append(f"  {undo}")
            lines.append("fi")
            lines.append("")
        return "\n".join(lines) + "\n"
    if shell in {"ps1", "powershell"}:
        lines = [
            f"# SuperTweaker {VERSION} export for {os_name}",
            "# Usage: powershell -File .\\supertweaker-export.ps1 [-Revert]",
            "param([switch]$Revert)",
            "$ErrorActionPreference = 'Stop'",
            "",
        ]
        for tid in ids:
            item = catalog[tid]
            title = loc(item.get("title"), "en")
            apply = item.get("apply") or ""
            undo = item.get("undo") or item.get("restore") or ""
            lines.append(f"# {tid}: {title}")
            lines.append("if (-not $Revert) {")
            lines.append(f"  cmd.exe /c {json.dumps(apply)}")
            lines.append("} else {")
            lines.append(f"  cmd.exe /c {json.dumps(undo)}")
            lines.append("}")
            lines.append("")
        return "\n".join(lines) + "\n"
    # bat
    lines = [
        "@echo off",
        f"rem SuperTweaker {VERSION} export for {os_name}",
        "rem Usage: supertweaker-export.bat apply|revert",
        "setlocal",
        'if "%~1"=="" goto :apply',
        'if /i "%~1"=="apply" goto :apply',
        'if /i "%~1"=="revert" goto :revert',
        "echo usage: %~nx0 apply^|revert",
        "exit /b 2",
        "",
        ":apply",
    ]
    for tid in ids:
        item = catalog[tid]
        lines.append(f"rem {tid}")
        lines.append(item.get("apply") or "rem missing apply")
    lines += ["exit /b %errorlevel%", "", ":revert"]
    for tid in ids:
        item = catalog[tid]
        lines.append(f"rem {tid}")
        lines.append(item.get("undo") or item.get("restore") or "rem missing undo")
    lines.append("exit /b %errorlevel%")
    return "\n".join(lines) + "\n"


def cmd_export(args: argparse.Namespace) -> int:
    ids = collect_export_ids(args)
    if not ids:
        print("nothing to export: pass --preset and/or tweak ids", file=sys.stderr)
        return 2
    shell = args.shell
    text = render_script(ids, "linux", shell)
    dest = Path(args.out) if args.out else DATA_DIR / f"supertweaker-export.{ 'ps1' if shell in {'ps1','powershell'} else 'bat' if shell=='bat' else 'sh'}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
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
