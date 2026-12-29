#!/bin/bash
# Try Download Manager from the source code, without building or installing it.
#
#   ./dev.sh          open Download Manager in its own window
#   ./dev.sh --browser  open it in your web browser instead
#   ./dev.sh test     run the automated tests
#   ./dev.sh setup    only create the Python environment
#
# Uses .venv for Python packages, and .dev-data for settings and history, so an
# installed copy of Download Manager is not affected and can stay open.
set -euo pipefail
cd "$(dirname "$0")"

if ! .venv/bin/python -c '' 2>/dev/null || [ requirements.txt -nt .venv/ready ]; then
  PY=""
  for p in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
           python3.13 python3.12 python3.11 python3 python3.10 python3.9 /usr/bin/python3; do
    if command -v "$p" >/dev/null && "$p" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
      PY=$(command -v "$p"); break
    fi
  done
  [ -n "$PY" ] || { echo "Download Manager needs Python 3.9 or later: https://www.python.org/downloads/macos/"; exit 1; }
  echo "Setting up .venv with $("$PY" --version)"
  "$PY" -m venv --clear .venv
  .venv/bin/python -m pip install --quiet --upgrade pip
  .venv/bin/python -m pip install --quiet -r requirements.txt
  touch .venv/ready
fi

case "${1:-}" in
  setup) echo "Ready. To use it in this Terminal: source .venv/bin/activate" ;;
  test) exec .venv/bin/python -m unittest discover tests -v ;;
  *) export HAUL_DATA="$PWD/.dev-data" HAUL_PORT=47616
     exec .venv/bin/python -m haul "$@" ;;
esac
