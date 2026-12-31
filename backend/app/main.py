"""FastAPI 入口：应用装配（路由、中间件、静态托管、启动任务）。"""
from __future__ import annotations

import logging
import sys
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .config import settings
from .db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("paperbuddy")

def _find_dist() -> Path:
    """定位前端构建产物目录（源码运行 / PyInstaller 冻结后的各种布局）。"""
    candidates: list[Path] = []
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        exe_dir = Path(sys.executable).resolve().parent
        candidates += [
            base / "web" / "dist",
            base.parent / "Resources" / "web" / "dist",
            exe_dir / "web" / "dist",
        ]
    here = Path(__file__).resolve()
    candidates += [
        here.parents[2] / "web" / "dist",  # backend/app/main.py -> 仓库根
        here.parents[1] / "web" / "dist",
    ]
    for c in candidates:
        if (c / "index.html").exists():
            return c
    return candidates[0]


DIST = _find_dist()

def _startup_tasks() -> None:
    """后台线程：校验本地库 FTS 索引。不阻塞 HTTP 服务就绪。"""
    from .repositories import papers as papers_repo

    try:
        db = SessionLocal()
        try:
            removed = papers_repo.prune_unused(db)
            if removed:
                log.info("pruned %s papers not in library", removed)
            if papers_repo.ensure_fts_synced(db):
                log.info("FTS index rebuilt")
        finally:
            db.close()
    except Exception:  # noqa: BLE001
        log.exception("FTS check failed")
    try:
        from .services import sources

        sources.feed_candidates(1)  # 预热在线源缓存（首次打开推送会更快）
    except Exception:  # noqa: BLE001
        log.exception("source warmup failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    # 数据库中的设置覆盖 .env / 默认值（数据目录仍由 .env 引导）
    try:
        from .services import appconfig

        db = SessionLocal()
        try:
            appconfig.load_from_db(db)
        finally:
            db.close()
    except Exception:  # noqa: BLE001
        log.exception("load settings from db failed")
    threading.Thread(target=_startup_tasks, daemon=True, name="startup").start()
    yield
    try:
        from .services import llm

        llm.close_client()
    except Exception:  # noqa: BLE001
        pass


app = FastAPI(title="Paper Buddy", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)

log.info("web dist: %s", DIST)
if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def spa(full_path: str):
    if full_path.startswith("api/"):
        return {"detail": "not found"}
    index = DIST / "index.html"
    if not index.exists():
        return HTMLResponse(
            "<h3>前端尚未构建</h3><p>请先运行 <code>cd web && npm run build</code>"
            "（开发时可用 <code>npm run dev</code>）。</p>",
            status_code=200,
        )
    candidate = DIST / full_path
    if full_path and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(index)
