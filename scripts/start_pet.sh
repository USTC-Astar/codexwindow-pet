#!/usr/bin/env bash
set -euo pipefail

APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

if [[ -x "$APP_DIR/CodexWindowPet" ]]; then
  exec "$APP_DIR/CodexWindowPet"
fi

if [[ -x "$APP_DIR/.venv/bin/python" ]]; then
  exec "$APP_DIR/.venv/bin/python" "$APP_DIR/run_pet.py"
fi

exec python3 "$APP_DIR/run_pet.py"
