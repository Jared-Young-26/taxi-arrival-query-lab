#!/usr/bin/env sh
# One command from a fresh clone to a running Query Lab. Options: ./run.sh --help
set -eu
cd "$(dirname "$0")"
for candidate in .venv/bin/python python3.12 python3 python; do
  if command -v "$candidate" >/dev/null 2>&1 &&
     "$candidate" -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' 2>/dev/null; then
    exec "$candidate" scripts/lab.py "$@"
  fi
done
echo "Python 3.12 was not found. Install it (https://www.python.org/downloads/ or your package manager)," >&2
echo "then rerun ./run.sh. The lab's pinned dependencies require exactly Python 3.12." >&2
exit 1
