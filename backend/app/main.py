"""FastAPI 入口：应用装配（路由、中间件、静态托管、启动任务）。"""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api import router
from .config import settings
from .db import SessionLocal, init_db

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("paperbuddy")

# 前端产物随应用打包（冻结后位于 _MEIPASS/web/dist）
DIST = Path(__file__).resolve().parents[2] / "web" / "dist"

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

if (DIST / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{full_path:path}")
def spa(full_path: str):
    if full_path.startswith("api/"):
        return {"detail": "not found"}
    index = DIST / "index.html"
    if not index.exists():
        return {"detail": "web/dist 尚未构建，请先运行 cd web && npm run build（开发时请用 npm run dev）"}
    candidate = DIST / full_path
    if full_path and candidate.is_file():
        return FileResponse(candidate)
    return FileResponse(index)
