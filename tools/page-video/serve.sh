#!/usr/bin/env bash
# The page-video test page (E13-S11): http://127.0.0.1:8781/ with its player framed from localhost:8782. Ctrl-C stops.
set -euo pipefail
exec python3 -I "$(dirname "${BASH_SOURCE[0]}")/serve.py" "$@"
