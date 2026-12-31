#!/usr/bin/env python3
"""Elevated helper. Accepts only catalog tweak ids and apply/restore/status."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from engine import apply_tweak, by_id  # noqa: E402


def main(argv: list[str]) -> int:
    if len(argv) < 4:
        print(json.dumps({"exitCode": 2, "stderr": "usage: helper.py <apply|restore|status> <tweak-id>...", "results": []}))
        return 2
    # Legacy form: helper.py <tweak-id> <op> linux
    if argv[2] in {"apply", "restore", "status"} and argv[1] not in {"apply", "restore", "status"}:
        op = argv[2]
        ids = [argv[1]]
    else:
        op = argv[1]
        ids = [item for item in argv[2:] if item != "linux"]
    if op not in {"apply", "restore", "status"} or not ids:
        print(json.dumps({"exitCode": 2, "stderr": "invalid op", "results": []}))
        return 2
    catalog = by_id("linux")
    results = []
    failed = 0
    for tweak_id in ids:
        if tweak_id not in catalog:
            results.append({"tweakId": tweak_id, "exitCode": 2, "stderr": "tweak id not in allowlist"})
            failed += 1
            continue
        result = apply_tweak(tweak_id, op, "linux")
        results.append(result)
        if result.get("exitCode") != 0:
            failed += 1
    print(json.dumps({"exitCode": 0 if failed == 0 else 1, "results": results}, ensure_ascii=False))
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
