# 在 Windows 上打包 Paper Buddy.exe
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Push-Location web
npm install
npm run build
Pop-Location

Push-Location backend
uv sync --extra desktop --extra dev
uv run pyinstaller `
  --noconfirm --clean --windowed `
  --name "Paper Buddy" `
  --paths ../backend `
  --add-data "../web/dist;web/dist" `
  --hidden-import webview `
  --hidden-import pystray `
  ../desktop/app.py
Pop-Location

Write-Host "exe 位于 backend/dist/Paper Buddy/Paper Buddy.exe"
