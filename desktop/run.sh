#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  demo) python3 -m healthconnect.demo ;;
  ingest) python3 -m healthconnect.ingest ;;
  web) python3 -m healthconnect.server ;;
  *) python3 -m healthconnect.app ;;
esac
