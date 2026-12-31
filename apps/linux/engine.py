#!/usr/bin/env python3
"""SuperTweaker v3 Linux engine: catalog, baseline, hosts markers, structured log."""
from __future__ import annotations

import fcntl
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def privileged() -> bool:
    return os.geteuid() == 0


def find_catalog_dir() -> Path:
    here = Path(__file__).resolve().parent
    installed = [
        ROOT / "catalog",
        here / "catalog",
        here.parent / "catalog",
    ]
    candidates = list(installed)
    if not privileged():
        override = os.environ.get("SUPERTWEAKER_CATALOG")
        if override:
            candidates.insert(0, Path(override))
        candidates.append(Path.cwd() / "catalog")
    for path in candidates:
        if (path / "linux.json").is_file() and (path / "presets.json").is_file():
            return path
    return ROOT / "catalog"


def default_data_dir() -> Path:
    if privileged():
        return Path("/var/lib/supertweaker")
    override = os.environ.get("SUPERTWEAKER_HOME")
    if override:
        return Path(override)
    return Path.home() / ".local/share/supertweaker"


CATALOG_DIR = find_catalog_dir()
DATA_DIR = default_data_dir()
HOSTS_START = "# >>> SuperTweaker v3 START"
HOSTS_END = "# <<< SuperTweaker v3 END"
HOSTS_BLOCK = [
    HOSTS_START,
    "0.0.0.0 vortex.data.microsoft.com",
    "0.0.0.0 settings-win.data.microsoft.com",
    HOSTS_END,
]


class EngineError(Exception):
    pass


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_data() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / "logs").mkdir(exist_ok=True)


def log_event(payload: dict[str, Any]) -> None:
    ensure_data()
    payload = {"timestamp": utc_now(), **payload}
    path = DATA_DIR / "logs" / "execution.jsonl"
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, ensure_ascii=False) + "\n")


def load_catalog(os_name: str = "linux") -> list[dict[str, Any]]:
    return json.loads((CATALOG_DIR / f"{os_name}.json").read_text(encoding="utf-8"))


def load_presets() -> dict[str, Any]:
    return json.loads((CATALOG_DIR / "presets.json").read_text(encoding="utf-8"))


def by_id(os_name: str = "linux") -> dict[str, dict[str, Any]]:
    return {item["id"]: item for item in load_catalog(os_name)}


def run_command(command: str, timeout: int = 60) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            command,
            shell=True,
            text=True,
            capture_output=True,
            timeout=timeout,
            env=os.environ.copy(),
        )
        return {
            "exitCode": proc.returncode,
            "stdout": proc.stdout,
            "stderr": proc.stderr,
        }
    except subprocess.TimeoutExpired as exc:
        return {
            "exitCode": 124,
            "stdout": exc.stdout or "",
            "stderr": f"timeout after {timeout}s",
            "exceptionType": "TimeoutExpired",
        }
    except OSError as exc:
        return {
            "exitCode": 1,
            "stdout": "",
            "stderr": str(exc),
            "exceptionType": type(exc).__name__,
        }


def baseline_path() -> Path:
    return DATA_DIR / "baseline.json"


def load_baseline() -> dict[str, Any] | None:
    path = baseline_path()
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        corrupt = path.with_name(path.name + f".corrupt-{datetime.now().strftime('%Y%m%d%H%M%S')}")
        shutil.copy2(path, corrupt)
        raise EngineError(f"baseline.json is corrupt; copy saved to {corrupt}") from exc


def write_json_atomic(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.name, dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def capture_baseline(tweak_ids: list[str], os_name: str = "linux") -> dict[str, Any]:
    ensure_data()
    lock_path = DATA_DIR / "baseline.lock"
    with open(lock_path, "a+", encoding="utf-8") as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        return _capture_baseline_locked(tweak_ids, os_name)


def _capture_baseline_locked(tweak_ids: list[str], os_name: str) -> dict[str, Any]:
    catalog = by_id(os_name)
    snapshot = load_baseline() or {
        "created": utc_now(),
        "os": os_name,
        "protected": True,
        "tweaks": {},
    }
    snapshot.setdefault("tweaks", {})
    added = 0
    for tweak_id in tweak_ids:
        if tweak_id in snapshot["tweaks"]:
            continue
        tweak = catalog.get(tweak_id)
        if not tweak:
            continue
        result = run_command(tweak.get("check") or tweak.get("status") or "true")
        snapshot["tweaks"][tweak_id] = {
            "check": result.get("stdout", ""),
            "exitCode": result.get("exitCode"),
            "existed": result.get("exitCode") == 0,
        }
        added += 1
    if added or not baseline_path().exists():
        write_json_atomic(baseline_path(), snapshot)
        log_event({"op": "baseline", "tweakCount": len(snapshot["tweaks"]), "exitCode": 0})
    return snapshot


def hosts_path() -> Path:
    if privileged():
        return Path("/etc/hosts")
    override = os.environ.get("SUPERTWEAKER_HOSTS")
    return Path(override) if override else Path("/etc/hosts")


def stat_mode(mode: int) -> int:
    return mode & 0o777


def read_hosts(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    newline = "\r\n" if b"\r\n" in raw else "\n"
    text = raw.decode("utf-8")
    return text, newline


def split_hosts(text: str) -> tuple[list[str], list[str] | None, list[str]]:
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == HOSTS_START]
    ends = [i for i, line in enumerate(lines) if line.strip() == HOSTS_END]
    if not starts and not ends:
        return lines, None, []
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        raise EngineError("hosts markers are damaged or duplicated")
    start, end = starts[0], ends[0]
    return lines[:start], lines[start : end + 1], lines[end + 1 :]


def write_hosts_atomic(path: Path, lines: list[str], newline: str) -> None:
    backup = path.with_name(path.name + f".supertweaker-{datetime.now().strftime('%Y%m%d%H%M%S')}.bak")
    if path.exists():
        shutil.copy2(path, backup, follow_symlinks=True)
    target = path.resolve() if path.is_symlink() else path
    mode = 0o644
    uid = gid = None
    if target.exists():
        st = target.stat()
        mode = stat_mode(st.st_mode)
        uid, gid = st.st_uid, st.st_gid
    fd, tmp_name = tempfile.mkstemp(prefix="hosts.", dir=str(target.parent))
    try:
        data = newline.join(lines)
        if lines:
            data += newline
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, mode)
        if uid is not None and privileged():
            os.chown(tmp_name, uid, gid)
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def hosts_apply() -> dict[str, Any]:
    path = hosts_path()
    text, newline = read_hosts(path)
    before, _block, after = split_hosts(text)
    write_hosts_atomic(path, before + HOSTS_BLOCK + after, newline)
    return {"exitCode": 0, "stdout": "hosts block applied", "stderr": ""}


def hosts_undo() -> dict[str, Any]:
    path = hosts_path()
    text, newline = read_hosts(path)
    before, block, after = split_hosts(text)
    if block is None:
        return {"exitCode": 0, "stdout": "no SuperTweaker hosts block", "stderr": ""}
    write_hosts_atomic(path, before + after, newline)
    return {"exitCode": 0, "stdout": "hosts block removed", "stderr": ""}


def resolve_command(tweak: dict[str, Any], op: str, baseline: dict[str, Any] | None) -> str:
    if op == "status":
        return tweak.get("check") or tweak.get("status") or "true"
    if op == "apply":
        command = tweak["apply"]
    elif op == "restore":
        command = tweak.get("undo") or tweak.get("restore") or ""
    else:
        raise EngineError(f"unknown op {op}")
    if command == "supertweaker-hosts-apply":
        return "__hosts_apply__"
    if command == "supertweaker-hosts-undo":
        return "__hosts_undo__"
    if command == "supertweaker-baseline-restore":
        saved = ((baseline or {}).get("tweaks") or {}).get(tweak["id"], {})
        stdout = (saved.get("check") or "").strip()
        if not stdout:
            raise EngineError("baseline missing for restore")
        if tweak.get("id") == "linux_io_scheduler_none_all_nvme":
            scheduler = parse_nvme_scheduler(stdout)
            return (
                "rm -f /etc/udev/rules.d/99-supertweaker-nvme-scheduler.rules; "
                "for d in /sys/block/nvme0n1/queue/scheduler /sys/block/nvme1n1/queue/scheduler /sys/block/nvme2n1/queue/scheduler /sys/block/nvme3n1/queue/scheduler; do "
                f'if [ -e "$d" ]; then echo {scheduler} > "$d"; fi; done'
            )
        if tweak.get("id") == "linux_sysctl_vm_dirty_background_bytes":
            lines = [line.strip() for line in stdout.splitlines() if line.strip()]
            if len(lines) < 2 or not lines[0].isdigit() or not lines[1].isdigit():
                raise EngineError("baseline dirty page values missing")
            return (
                "rm -f /etc/sysctl.d/99-supertweaker-linux_sysctl_vm_dirty_background_bytes.conf && "
                f"sysctl -w vm.dirty_background_bytes={lines[0]} && "
                f"sysctl -w vm.dirty_background_ratio={lines[1]}"
            )
        if tweak.get("id") == "linux_sysctl_kernel_sysrq_safe":
            value = stdout.splitlines()[-1].strip()
            if not value.isdigit():
                raise EngineError("baseline sysrq missing")
            return (
                "rm -f /etc/sysctl.d/99-supertweaker-linux_sysctl_kernel_sysrq_safe.conf && "
                f"sysctl -w kernel.sysrq={value}"
            )
        if tweak.get("id") == "linux_thp_shmem_advise":
            mode = "never"
            for token in stdout.replace("[", " [").replace("]", "] ").split():
                if token.startswith("[") and token.endswith("]"):
                    mode = token[1:-1]
                    break
            return (
                "rm -f /etc/tmpfiles.d/99-supertweaker-thp-shmem.conf /etc/tmpfiles.d/supertweaker-thp-shmem.conf && "
                f"echo {mode} > /sys/kernel/mm/transparent_hugepage/shmem_enabled"
            )
        if tweak.get("undo") not in {"", "supertweaker-baseline-restore"}:
            return tweak["undo"]
        raise EngineError("baseline restore is not implemented for this tweak")
    if op == "restore":
        saved = ((baseline or {}).get("tweaks") or {}).get(tweak.get("id") or "", {})
        if saved and saved.get("existed") is False:
            deleted = delete_if_absent(tweak)
            if deleted:
                return deleted
        restored = restore_saved_value(tweak, saved)
        if restored:
            return restored
    return command


def delete_if_absent(tweak: dict[str, Any]) -> str | None:
    apply = tweak.get("apply") or ""
    if "gsettings set " in apply:
        parts = apply.split()
        if len(parts) >= 4 and parts[0] == "gsettings" and parts[1] == "set":
            return f"gsettings reset {parts[2]} {parts[3]}"
    if apply.startswith("sysctl ") or "sysctl -w " in apply:
        return None
    return None


def restore_saved_value(tweak: dict[str, Any], saved: dict[str, Any]) -> str | None:
    stdout = (saved.get("check") or "").strip()
    if not stdout or saved.get("existed") is False:
        return None
    apply = tweak.get("apply") or ""
    if "gsettings set " in apply:
        parts = apply.split()
        if len(parts) >= 4:
            value = stdout.splitlines()[-1].strip()
            return f"gsettings set {parts[2]} {parts[3]} {value}"
    return None


def parse_nvme_scheduler(stdout: str) -> str:
    for token in stdout.replace("[", " [").replace("]", "] ").split():
        if token.startswith("[") and token.endswith("]"):
            name = token[1:-1]
            if name.replace("-", "").replace("_", "").isalnum():
                return name
    raise EngineError("could not parse NVMe scheduler from baseline")


def apply_tweak(tweak_id: str, op: str, os_name: str = "linux", dry_run: bool = False) -> dict[str, Any]:
    catalog = by_id(os_name)
    tweak = catalog.get(tweak_id)
    if not tweak:
        result = {"tweakId": tweak_id, "op": op, "exitCode": 2, "stderr": "unknown tweak id", "stdout": ""}
        log_event(result)
        return result
    if op in {"apply", "restore"} and tweak.get("reversible") is False and op == "restore":
        result = {"tweakId": tweak_id, "op": op, "exitCode": 4, "stderr": "tweak is not reversible", "stdout": ""}
        log_event(result)
        return result
    if op == "apply" and not dry_run:
        capture_baseline([tweak_id], os_name)
    baseline = load_baseline()
    try:
        command = resolve_command(tweak, op, baseline)
    except EngineError as exc:
        result = {
            "tweakId": tweak_id,
            "op": op,
            "exitCode": 1,
            "stdout": "",
            "stderr": str(exc),
            "exceptionType": "EngineError",
        }
        log_event(result)
        return result
    if dry_run:
        result = {"tweakId": tweak_id, "op": op, "exitCode": 0, "stdout": command, "stderr": "", "dryRun": True}
        log_event(result)
        return result
    try:
        if command == "__hosts_apply__":
            result = hosts_apply()
        elif command == "__hosts_undo__":
            result = hosts_undo()
        else:
            result = run_command(command)
    except (EngineError, OSError) as exc:
        result = {"exitCode": 1, "stdout": "", "stderr": str(exc), "exceptionType": type(exc).__name__}
    payload = {"tweakId": tweak_id, "op": op, **result}
    if op == "apply" and result.get("exitCode") == 0 and tweak.get("check_applied"):
        verify = run_command(tweak.get("check") or "true")
        payload["verify"] = verify
        if tweak["check_applied"] not in (verify.get("stdout") or ""):
            payload["exitCode"] = 3
            payload["stderr"] = (payload.get("stderr") or "") + " state did not match expected value"
    log_event(payload)
    return payload


def export_preset(path: Path, selected: list[str], os_name: str = "linux") -> None:
    write_json_atomic(path, {"format": "stpreset", "os": os_name, "tweaks": selected})


def import_preset(path: Path) -> list[str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("format") != "stpreset":
        raise EngineError("not a .stpreset file")
    return list(data.get("tweaks") or [])
