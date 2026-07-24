#!/usr/bin/env bash
set -euo pipefail

# 无论从哪个目录调用，都先定位并进入项目根目录。
APP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$APP_DIR"

# 分发环境优先使用无需 Python 依赖的单文件成品。
if [[ -x "$APP_DIR/CodexWindowPet" ]]; then
  exec "$APP_DIR/CodexWindowPet"
fi

# 开发环境其次使用项目自己的虚拟环境。
if [[ -x "$APP_DIR/.venv/bin/python" ]]; then
  exec "$APP_DIR/.venv/bin/python" "$APP_DIR/run_pet.py"
fi

# 最后回退到系统 Python，依赖需由用户提前安装。
exec python3 "$APP_DIR/run_pet.py"
