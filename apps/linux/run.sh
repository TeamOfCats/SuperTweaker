#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [[ "${EUID}" -eq 0 ]]; then
  case "${1:-}" in
    list|show|apply|revert|status|preset|export|version|help|--help|-h|--cli|--lang|--json|--helper) ;;
    *)
      echo "SuperTweaker must not run as root." >&2
      exit 1
      ;;
  esac
fi
if [[ "${1:-}" =~ ^(list|show|apply|revert|status|preset|export|version|help|--help|-h|--cli|--lang|--json|--helper)$ ]]; then
  bin=""
  for candidate in ./supertweaker-core ./supertweaker ../../core/target/release/supertweaker ../../core/target/debug/supertweaker; do
    if [[ -x "$candidate" ]]; then bin="$candidate"; break; fi
  done
  if [[ -z "$bin" ]]; then
    echo "supertweaker core binary not found; run cargo build --release in core/" >&2
    exit 1
  fi
  if [[ "${1:-}" == "--helper" ]]; then
    exec "$bin" "$@"
  fi
  if [[ "${1:-}" == "--cli" ]]; then
    shift
  fi
  exec "$bin" --os linux "$@"
fi
exec python3 ./supertweaker.py "$@"
