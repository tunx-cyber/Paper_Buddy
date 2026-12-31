#!/usr/bin/env bash
# 在 macOS 上打包 Paper Buddy.app 并生成可分发压缩包
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

(cd web && npm install && npm run build)
cd backend
uv sync --extra dev

uv run pyinstaller \
  --noconfirm --clean --windowed \
  --name "Paper Buddy" \
  --paths "$ROOT/backend" \
  --add-data "$ROOT/web/dist:web/dist" \
  --add-data "$ROOT/.env.example:." \
  --collect-all webview \
  --collect-all pystray \
  --collect-submodules app \
  --exclude-module numpy \
  --exclude-module scipy \
  --exclude-module matplotlib \
  --exclude-module onnxruntime \
  --exclude-module networkx \
  --exclude-module pymupdf_layout \
  --exclude-module pymupdf4llm \
  --exclude-module tkinter \
  --exclude-module _tkinter \
  --exclude-module unittest \
  --exclude-module pydoc \
  --exclude-module doctest \
  --exclude-module setuptools \
  --exclude-module pip \
  --exclude-module wheel \
  --exclude-module PyQt5 \
  --exclude-module PyQt6 \
  --exclude-module PySide6 \
  --exclude-module IPython \
  --exclude-module jupyter \
  --exclude-module pytest \
  --exclude-module sphinx \
  --exclude-module lib2to3 \
  --hidden-import app.main \
  --hidden-import "app.api" \
  --hidden-import "app.api.ai" \
  --hidden-import "app.api.feed" \
  --hidden-import "app.api.folders" \
  --hidden-import "app.api.library" \
  --hidden-import "app.api.papers" \
  --hidden-import "app.api.search" \
  --hidden-import "app.api.system" \
  --hidden-import "app.api.deps" \
  --hidden-import "app.crawlers.arxiv" \
  --hidden-import "app.crawlers.openalex" \
  --hidden-import "app.crawlers.acl_anthology" \
  --hidden-import "app.crawlers.openreview" \
  --hidden-import "app.crawlers.venues" \
  --hidden-import "app.repositories.papers" \
  --hidden-import "app.repositories.library" \
  --hidden-import "app.repositories.cache" \
  --hidden-import "app.services.appconfig" \
  --hidden-import "app.services.analyze" \
  --hidden-import "app.services.export" \
  --hidden-import "app.services.feed" \
  --hidden-import "app.services.figures" \
  --hidden-import "app.services.library" \
  --hidden-import "app.services.llm" \
  --hidden-import "app.services.pdf" \
  --hidden-import "app.services.search" \
  --hidden-import "app.services.serializers" \
  --hidden-import "app.services.sources" \
  --hidden-import "app.services.translate" \
  --hidden-import uvicorn.logging \
  --hidden-import uvicorn.loops.auto \
  --hidden-import uvicorn.protocols.http.auto \
  --hidden-import uvicorn.protocols.websockets.auto \
  --hidden-import uvicorn.lifespan.on \
  ../desktop/paperbuddy_desktop.py

APP="dist/Paper Buddy.app"
if [ ! -d "$APP" ]; then
  echo "打包失败：未找到 $APP" >&2
  exit 1
fi
# 去掉扩展属性签名（分发更干净）；本机构建默认 ad-hoc 签名
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
xattr -cr "$APP" 2>/dev/null || true

mkdir -p ../release
ARCH="$(uname -m)"
OUT="../release/PaperBuddy-macOS-${ARCH}.zip"
rm -f "$OUT"
ditto -c -k --sequesterRsrc --keepParent "$APP" "$OUT"
echo "完成：$OUT"
