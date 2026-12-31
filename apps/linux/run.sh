#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${EUID}" -eq 0 ]]; then
  case "${1:-}" in
    list|show|apply|revert|status|preset|export|version|help|--help|-h|--cli|--lang) ;;
    *)
      echo "SuperTweaker must not run as root." >&2
      exit 1
      ;;
  esac
fi
exec python3 ./supertweaker.py "$@"
