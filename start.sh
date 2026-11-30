#!/usr/bin/env sh
# start.sh - starts the Vision Vest laptop program (Linux / macOS). Runs setup.sh first if needed.
#   ./start.sh            normal run          ./start.sh --demo     no hardware
cd "$(dirname "$0")"
if [ ! -f .venv/setup.done ]; then
  echo "Setup has not finished yet. Starting setup.sh first ..."
  sh ./setup.sh || true
fi
[ -x .venv/bin/python ] || exit 1
exec .venv/bin/python laptop/app.py "$@"
