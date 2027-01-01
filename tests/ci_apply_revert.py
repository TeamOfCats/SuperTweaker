#!/usr/bin/env python3
"""Apply -> check -> revert -> check every tweak below high on the current OS."""
from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def os_name() -> str:
    system = platform.system().lower()
    if system.startswith("win"):
        return "windows"
    if system == "darwin":
        return "macos"
    return "linux"


def core_bin() -> Path:
    env = os.environ.get("SUPERTWEAKER_CORE")
    if env:
        return Path(env)
    names = ["supertweaker.exe", "supertweaker"]
    for folder in (ROOT / "core" / "target" / "release", ROOT / "core" / "target" / "debug"):
        for name in names:
            candidate = folder / name
            if candidate.is_file():
                return candidate
    raise SystemExit("supertweaker core binary not found")


def run_core(args: list[str], home: Path) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["SUPERTWEAKER_CATALOG"] = str(ROOT / "catalog")
    env["SUPERTWEAKER_HOME"] = str(home)
    env["SUPERTWEAKER_ALLOW_MANUAL"] = "1"
    return subprocess.run(
        [str(core_bin()), "--json", "--os", os_name(), *args],
        text=True,
        capture_output=True,
        env=env,
    )


def missing_target(item: dict) -> str | None:
    current = os_name()
    for op in item.get("ops") or []:
        if op.get("kind") == "gsettings" and current == "linux":
            schema = op.get("schema")
            key = op.get("key")
            listed = subprocess.run(
                ["gsettings", "list-keys", schema],
                text=True,
                capture_output=True,
            )
            if listed.returncode != 0 or key not in listed.stdout.split():
                return f"gsettings key missing on this runner: {schema} {key}"
            readable = subprocess.run(
                ["gsettings", "get", schema, key],
                text=True,
                capture_output=True,
            )
            if readable.returncode != 0:
                return f"gsettings key unreadable on this runner: {schema} {key}"
            value = str(op.get("value", ""))
            rng = subprocess.run(["gsettings", "range", schema, key], text=True, capture_output=True)
            if rng.returncode == 0 and rng.stdout.startswith("enum"):
                allowed = [line.strip().strip("'") for line in rng.stdout.splitlines()[1:] if line.strip()]
                if value and value not in allowed:
                    return f"gsettings value not in range on this runner: {schema} {key}={value}"
        if op.get("kind") == "command" and current == "linux":
            apply = op.get("apply") or item.get("apply") or ""
            if ("kwriteconfig" in apply or "balooctl" in apply) and not any(
                subprocess.call(["which", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) == 0
                for name in ("kwriteconfig6", "kwriteconfig5", "balooctl6", "balooctl")
            ):
                return "KDE tools are not installed on this runner"
            if "pw-metadata" in apply and subprocess.call(["which", "pw-metadata"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
                return "pw-metadata is not installed on this runner"
            if "wireplumber" in apply and subprocess.call(["which", "wireplumber"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) != 0:
                return "wireplumber is not installed on this runner"
            if "wireplumber" in apply or "pipewire" in apply or "pw-metadata" in apply:
                user = subprocess.run(["systemctl", "--user", "is-system-running"], text=True, capture_output=True)
                if user.returncode != 0:
                    return "user systemd/pipewire session is not available on this runner"
        if op.get("kind") == "service" and current == "windows" and op.get("manager") == "windows":
            query = subprocess.run(["sc", "query", op.get("name", "")], text=True, capture_output=True)
            blob = (query.stdout + query.stderr).lower()
            if query.returncode != 0 and ("does not exist" in blob or "1060" in blob):
                return f"Windows service is not installed on this runner: {op.get('name')}"
    if item.get("id") == "linux_intel_iommu_igfx_off_note":
        return "note-only tweak has no reversible effect"
    return None


def os_gate(item: dict) -> str | None:
    applies = item.get("applies_to") or []
    if not applies or os_name() != "windows":
        return None
    build = windows_build()
    tags = {"windows"}
    if build >= 22000:
        tags.add("win11")
        if build >= 26100:
            tags.add("win11-24h2")
    elif build:
        tags.add("win10")
    if any(tag in tags for tag in applies):
        return None
    return "tweak does not apply to this OS profile: " + ",".join(sorted(tags))


def windows_build() -> int:
    if os_name() != "windows":
        return 0
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion")
        value, _ = winreg.QueryValueEx(key, "CurrentBuildNumber")
        return int(value)
    except OSError:
        return 0


def windows_runner_limit(item: dict) -> str | None:
    if os_name() != "windows":
        return None
    tid = item.get("id") or ""
    if tid == "win_power_disable_hibernation":
        probe = subprocess.run(["powercfg", "/a"], text=True, capture_output=True)
        blob = (probe.stdout + probe.stderr).lower()
        if "does not support hibernation" in blob or "hibernate" not in blob:
            return "this runner firmware does not support hibernation"
    if tid == "win_mm_disable_memory_compression":
        probe = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "try { $null = Get-MMAgent; 'ok' } catch { 'missing' }"],
            text=True,
            capture_output=True,
        )
        if "ok" not in (probe.stdout or ""):
            return "Get-MMAgent is unavailable on this runner"
        sysmain = subprocess.run(["sc", "qc", "SysMain"], text=True, capture_output=True)
        blob = (sysmain.stdout + sysmain.stderr).upper()
        if sysmain.returncode != 0 or ("START_TYPE" in blob and "DISABLED" in blob):
            return "SysMain is disabled on this runner, so Disable-MMAgent returns error 1058"
    if tid == "win_net_disable_smb1":
        probe = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "(Get-WindowsOptionalFeature -Online -FeatureName SMB1Protocol -ErrorAction SilentlyContinue).State",
            ],
            text=True,
            capture_output=True,
        )
        state = (probe.stdout or "").strip()
        if probe.returncode != 0 or not state or "PayloadRemoved" in state or state == "DisabledWithPayloadRemoved":
            return "SMB1 payload is not installed on this runner"
    return None


def missing_windows_task(item: dict) -> str | None:
    if os_name() != "windows":
        return None
    for op in item.get("ops") or []:
        if op.get("kind") != "scheduled_task":
            continue
        name = op.get("name") or ""
        query = subprocess.run(["schtasks", "/Query", "/TN", name], text=True, capture_output=True)
        blob = (query.stdout + query.stderr).lower()
        if query.returncode != 0 and ("does not exist" in blob or "cannot find" in blob):
            return f"scheduled task is not installed on this runner: {name}"
    return None


def core_error(proc: subprocess.CompletedProcess[str]) -> str:
    try:
        payload = json.loads(proc.stdout or "{}")
        results = payload.get("results") or []
        if results:
            return (results[0].get("stderr") or results[0].get("stdout") or "")[-400:]
        if payload.get("error"):
            return str(payload.get("error"))[-400:]
    except json.JSONDecodeError:
        pass
    return (proc.stderr or proc.stdout or "")[-400:]


def parse_status(proc: subprocess.CompletedProcess[str]) -> str:
    try:
        payload = json.loads(proc.stdout or "{}")
        results = payload.get("results") or []
        if results:
            return results[0].get("status") or ""
    except json.JSONDecodeError:
        return ""
    return ""


def main() -> int:
    current = os_name()
    catalog = json.loads((ROOT / "catalog" / f"{current}.json").read_text(encoding="utf-8"))
    home = Path(os.environ.get("SUPERTWEAKER_CI_HOME") or (ROOT / ".ci-home"))
    home.mkdir(parents=True, exist_ok=True)
    below_high = [
        item
        for item in catalog
        if item.get("risk") not in {"high", "manual_only"} and not item.get("manual_only")
    ]
    verified = []
    failed = []
    skipped = []
    for item in below_high:
        tid = item["id"]
        if item.get("requires_admin") and os.environ.get("SUPERTWEAKER_CI_ADMIN") != "1":
            skipped.append({"id": tid, "reason": "requires admin; runner is not elevated"})
            continue
        missing = missing_target(item)
        if missing:
            skipped.append({"id": tid, "reason": missing})
            continue
        gate = os_gate(item)
        if gate:
            skipped.append({"id": tid, "reason": gate})
            continue
        missing_task = missing_windows_task(item)
        if missing_task:
            skipped.append({"id": tid, "reason": missing_task})
            continue
        runner_limit = windows_runner_limit(item)
        if runner_limit:
            skipped.append({"id": tid, "reason": runner_limit})
            continue
        if not item.get("reversible", True):
            skipped.append({"id": tid, "reason": "irreversible; apply/revert loop does not apply"})
            continue
        before = parse_status(run_core(["status", tid], home))
        applied = run_core(["apply", tid], home)
        after = parse_status(run_core(["status", tid], home))
        reverted = run_core(["revert", tid], home)
        restored = parse_status(run_core(["status", tid], home))
        ok = (
            applied.returncode == 0
            and reverted.returncode == 0
            and after == "applied"
            and restored in {"idle", before, ""}
        )
        if ok:
            verified.append(tid)
        else:
            failed.append(
                {
                    "id": tid,
                    "apply": applied.returncode,
                    "revert": reverted.returncode,
                    "after": after,
                    "restored": restored,
                    "stderr": core_error(reverted) if reverted.returncode else core_error(applied),
                }
            )
    report = {
        "os": current,
        "below_high": len(below_high),
        "verified": len(verified),
        "failed": len(failed),
        "skipped": len(skipped),
        "coverage_pct": round(100.0 * len(verified) / max(1, len(below_high)), 1),
        "failures": failed,
        "skipped_sample": skipped[:20],
    }
    out = ROOT / "docs" / f"ci-coverage-{current}.json"
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("os", "below_high", "verified", "failed", "skipped", "coverage_pct")}))
    if failed:
        print(json.dumps(failed[:5], ensure_ascii=False))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
