# 在 Windows 上打包 Paper Buddy 并生成可分发压缩包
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
  --paths ../backend `
  --add-data "../web/dist;web/dist" `
  --add-data "../.env.example;.env.example" `
  --collect-all webview `
  --collect-all pystray `
  --hidden-import app.main `
  --hidden-import app.api `
  --hidden-import app.api.ai `
  --hidden-import app.api.feed `
  --hidden-import app.api.folders `
  --hidden-import app.api.library `
  --hidden-import app.api.papers `
  --hidden-import app.api.search `
  --hidden-import app.api.system `
  --hidden-import app.api.deps `
  --hidden-import app.crawlers.arxiv `
  --hidden-import app.crawlers.openalex `
  --hidden-import app.crawlers.acl_anthology `
  --hidden-import app.crawlers.openreview `
  --hidden-import app.crawlers.venues `
  --hidden-import app.repositories.papers `
  --hidden-import app.repositories.library `
  --hidden-import app.repositories.cache `
  --hidden-import app.services.appconfig `
  --hidden-import app.services.analyze `
  --hidden-import app.services.export `
  --hidden-import app.services.feed `
  --hidden-import app.services.figures `
  --hidden-import app.services.library `
  --hidden-import app.services.llm `
  --hidden-import app.services.pdf `
  --hidden-import app.services.search `
  --hidden-import app.services.serializers `
  --hidden-import app.services.sources `
  --hidden-import app.services.translate `
  --hidden-import uvicorn.logging `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.protocols.websockets.auto `
  --hidden-import uvicorn.lifespan.on `
  ../desktop/paperbuddy_desktop.py
Pop-Location

New-Item -ItemType Directory -Force -Path release | Out-Null
$zip = "release\PaperBuddy-Windows-x64.zip"
if (Test-Path $zip) { Remove-Item $zip }
Compress-Archive -Path "backend\dist\Paper Buddy\*" -DestinationPath $zip
Write-Host "完成：$zip"
