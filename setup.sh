#!/usr/bin/env sh
# setup.sh - one-time setup on Linux / macOS (same steps as setup.bat).
#   ./setup.sh            all steps
#   ./setup.sh pico       one step: wifi | pico | esp32 | model | firewall | voice | test-pico
# Linux: your user needs serial-port access:  sudo usermod -aG dialout $USER  (then log out and in)
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  PY=""
  for v in python3.12 python3.11 python3.13 python3.10 python3; do
    if command -v "$v" >/dev/null 2>&1; then PY="$v"; break; fi
  done
  [ -z "$PY" ] && { echo "Python 3.10 - 3.13 is needed: https://www.python.org/downloads/"; exit 1; }
  echo "Preparing the Python environment ..."
  "$PY" -m venv .venv
fi
if ! cmp -s requirements.txt .venv/requirements.installed; then
  echo "Installing Python packages (5-15 minutes the first time) ..."
  .venv/bin/python -m pip install --disable-pip-version-check -q --upgrade pip
  .venv/bin/python -m pip install --disable-pip-version-check -r requirements.txt
  cp requirements.txt .venv/requirements.installed
fi
exec .venv/bin/python laptop/setup_tool.py "$@"
