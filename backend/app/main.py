"""FastAPI 入口。"""
from __future__ import annotations

import logging
import threading
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from .api.routes import router
from .config import settings
from .db import SessionLocal, init_db
from .models import Paper

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("paperbuddy")

# 前端产物随应用打包（冻结后位于 _MEIPASS/web/dist）
DIST = Path(__file__).resolve().parents[2] / "web" / "dist"


def _ensure_fts() -> None:
    """启动时检查 FTS 索引与论文表是否一致，不一致则重建。"""
    from sqlalchemy import text

    from .crawlers.arxiv import rebuild_fts

    db = SessionLocal()
    try:
        n_papers = db.execute(select(func.count()).select_from(Paper)).scalar_one()
        n_fts = db.execute(text("SELECT COUNT(*) FROM papers_fts")).scalar_one()
        if n_papers != n_fts:
            log.info("FTS out of sync (%s papers / %s indexed), rebuilding", n_papers, n_fts)
            rebuild_fts(db)
    finally:
        db.close()


_scheduler_mod = None


def _startup_tasks() -> None:
    """后台线程：FTS 校验、定时任务、首次抓取。不阻塞 HTTP 服务就绪。"""
    global _scheduler_mod
    try:
        _ensure_fts()
    except Exception:  # noqa: BLE001
        log.exception("FTS check failed")
    try:
        from . import scheduler as sched

        sched.start()
        _scheduler_mod = sched
    except Exception:  # noqa: BLE001
        log.exception("scheduler start failed")
    if settings.sync_on_start:
        try:
            db = SessionLocal()
            try:
                empty = db.execute(select(func.count()).select_from(Paper)).scalar_one() == 0
            finally:
                db.close()
            if empty:
                from .crawlers import arxiv

                if not arxiv.status().get("running"):
                    log.info("empty library, starting initial arxiv sync")
                    arxiv.sync()
        except Exception:  # noqa: BLE001
            log.exception("initial sync failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    threading.Thread(target=_startup_tasks, daemon=True, name="startup").start()
    yield
    if _scheduler_mod is not None:
        _scheduler_mod.shutdown()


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
