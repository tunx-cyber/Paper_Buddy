#!/usr/bin/env bash
# 在 macOS 上打包 Paper Buddy.app
set -euo pipefail
cd "$(dirname "$0")/.."

(cd web && npm install && npm run build)
cd backend
uv sync --extra desktop --extra dev

uv run pyinstaller \
  --noconfirm --clean --windowed \
  --name "Paper Buddy" \
  --paths ../backend \
  --add-data "../web/dist:web/dist" \
  --hidden-import webview \
  --hidden-import pystray \
  ../desktop/app.py

echo "App 位于 backend/dist/Paper Buddy.app"
