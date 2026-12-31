#!/usr/bin/env python3
"""Thin Linux GUI client for the shared SuperTweaker core binary."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def find_binary() -> Path:
    candidates = [
        HERE / "supertweaker-core",
        HERE / "supertweaker",
        ROOT / "core" / "target" / "release" / "supertweaker",
        ROOT / "core" / "target" / "debug" / "supertweaker",
    ]
    for path in candidates:
        resolved = path.resolve()
        if resolved.is_file() and os.access(resolved, os.X_OK):
            return resolved
    raise FileNotFoundError("supertweaker core binary not found; build core/ with cargo build --release")


def run_cli(args: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["SUPERTWEAKER_ALLOW_MANUAL"] = "1"
    proc = subprocess.run(
        [str(find_binary()), *args],
        text=True,
        capture_output=True,
        check=False,
        env=env,
    )
    if check and proc.returncode != 0:
        raise RuntimeError(proc.stderr or proc.stdout or f"core exited {proc.returncode}")
    return proc


def mutate(ids: list[str], op: str, dry_run: bool = False) -> list[dict]:
    args = ["--json", "--os", "linux", op]
    if dry_run:
        args.append("--dry-run")
    args.extend(ids)
    try:
        proc = run_cli(args)
    except FileNotFoundError as exc:
        return [{"tweakId": tid, "exitCode": 1, "stderr": str(exc), "stdout": ""} for tid in ids]
    if not (proc.stdout or "").strip():
        return [{"tweakId": tid, "exitCode": proc.returncode or 1, "stderr": proc.stderr, "stdout": ""} for tid in ids]
    try:
        payload = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return [{"tweakId": tid, "exitCode": 1, "stderr": f"invalid core JSON: {exc}", "stdout": proc.stdout} for tid in ids]
    return list(payload.get("results") or [])


def apply_tweak(tweak_id: str, op: str, dry_run: bool = False) -> dict:
    results = mutate([tweak_id], op, dry_run=dry_run)
    return results[0] if results else {"tweakId": tweak_id, "exitCode": 1, "stderr": "empty core response", "stdout": ""}


def status_many(ids: list[str]) -> dict[str, str]:
    if not ids:
        return {}
    out: dict[str, str] = {}
    for row in mutate(ids, "status"):
        out[row.get("tweakId") or ""] = row.get("status") or ("applied" if row.get("exitCode") == 0 else "idle")
    return out


def catalog_hash() -> str:
    proc = run_cli(["--os", "linux", "catalog-hash"])
    return (proc.stdout or "").strip()


def elevate(ids: list[str], op: str) -> dict:
    pkexec = shutil.which("pkexec")
    if not pkexec:
        return {"exitCode": 1, "stderr": "pkexec is not installed", "results": []}
    proc = subprocess.run(
        [pkexec, str(find_binary()), "--helper", op, ",".join(ids), "--catalog-hash", catalog_hash()],
        text=True,
        capture_output=True,
    )
    if not (proc.stdout or "").strip():
        return {"exitCode": proc.returncode or 1, "stderr": proc.stderr or "elevation cancelled", "results": []}
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return {"exitCode": 1, "stderr": str(exc), "results": []}


def export_script(ids: list[str], dest: Path, shell: str = "bash") -> None:
    proc = run_cli(["--os", "linux", "export", "--shell", shell, "--out", str(dest), *ids], check=True)
    _ = proc
