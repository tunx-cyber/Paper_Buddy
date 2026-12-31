# 在 Windows 上打包 Paper Buddy 并生成可分发压缩包（需 Node.js 与 uv）
$ErrorActionPreference = "Stop"
$ROOT = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $ROOT

Push-Location web
npm install
npm run build
Pop-Location

Push-Location backend
uv sync --extra dev
uv run pyinstaller `
  --noconfirm --clean --windowed `
  --name "Paper Buddy" `
  --paths "$ROOT\backend" `
  --add-data "$ROOT\web\dist;web/dist" `
  --add-data "$ROOT\.env.example;." `
  --collect-all webview `
  --collect-all pystray `
  --collect-submodules app `
  --hidden-import uvicorn.logging `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.protocols.websockets.auto `
  --hidden-import uvicorn.lifespan.on `
  --exclude-module numpy `
  --exclude-module scipy `
  --exclude-module matplotlib `
  --exclude-module onnxruntime `
  --exclude-module networkx `
  --exclude-module pymupdf_layout `
  --exclude-module pymupdf4llm `
  --exclude-module tkinter `
  --exclude-module _tkinter `
  --exclude-module unittest `
  --exclude-module pydoc `
  --exclude-module doctest `
  --exclude-module setuptools `
  --exclude-module pip `
  --exclude-module wheel `
  --exclude-module PyQt5 `
  --exclude-module PyQt6 `
  --exclude-module PySide6 `
  --exclude-module IPython `
  --exclude-module jupyter `
  --exclude-module pytest `
  --exclude-module sphinx `
  --exclude-module lib2to3 `
  "$ROOT\desktop\paperbuddy_desktop.py"
Pop-Location

New-Item -ItemType Directory -Force -Path release | Out-Null
$zip = "release\PaperBuddy-Windows-x64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "backend\dist\Paper Buddy\*" -DestinationPath $zip
Write-Host "完成：$zip"
