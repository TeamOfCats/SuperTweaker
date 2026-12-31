#!/usr/bin/env python3
"""Compatibility wrapper: elevated work is owned by `supertweaker --helper`."""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from core_client import catalog_hash, find_binary  # noqa: E402


def main(argv: list[str]) -> int:
    binary = find_binary()
    if len(argv) < 3:
        os.execv(str(binary), [str(binary), "--helper"])
    # Legacy: helper.py apply id1 id2   or helper.py id apply linux
    if argv[2] in {"apply", "restore", "status"} and argv[1] not in {"apply", "restore", "status"}:
        op = argv[2]
        ids = argv[1]
    else:
        op = argv[1]
        ids = ",".join(item for item in argv[2:] if item != "linux")
    os.execv(str(binary), [str(binary), "--helper", op, ids, "--catalog-hash", catalog_hash()])
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
