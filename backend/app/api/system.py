"""系统相关接口：状态与配置。"""
from __future__ import annotations

import os

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..repositories import papers as papers_repo
from ..schemas import ClearCacheIn, DataDirIn, LlmSettingsIn, SourceSettingsIn
from ..services import appconfig, sources

router = APIRouter(tags=["system"])


@router.get("/status")
def status(db: Session = Depends(get_db)):
    latest = papers_repo.latest_published(db)
    return {
        "papers": papers_repo.count(db),  # 本地库中保存的论文数（用户关心过的）
        "latest_published": latest.isoformat() if latest else None,
        "categories": settings.categories,
        "venues": settings.venue_list,
        "feed_window_days": settings.feed_window_days,
        "ai_enabled": settings.ai_enabled,
        "ai_ready": settings.ai_ready,
        "llm_model": settings.llm_model,
        "cache_size": sources.cache_size(),
        "desktop": os.environ.get("PAPERBUDDY_DESKTOP") == "1",
    }


@router.put("/settings/llm")
def update_llm(body: LlmSettingsIn, db: Session = Depends(get_db)):
    return appconfig.update_llm_settings(
        db,
        api_key=body.api_key,
        base_url=body.base_url,
        model=body.model,
        reasoning_model=body.reasoning_model,
    )


@router.put("/settings/sources")
def update_sources(body: SourceSettingsIn, db: Session = Depends(get_db)):
    return appconfig.update_source_settings(
        db,
        arxiv_categories=body.arxiv_categories,
        venues=body.venues,
        feed_window_days=body.feed_window_days,
        source_cache_minutes=body.source_cache_minutes,
    )


@router.put("/settings/data-dir")
def update_data_dir(body: DataDirIn):
    try:
        return appconfig.update_data_dir(body.path, body.migrate)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except OSError as e:
        raise HTTPException(500, f"迁移失败：{e}") from e


@router.post("/system/clear-cache")
def clear_cache(body: ClearCacheIn, db: Session = Depends(get_db)):
    if body.what not in ("all", "figures", "pdfs"):
        raise HTTPException(400, "what 必须为 all / figures / pdfs")
    return appconfig.clear_caches(body.what)


@router.post("/system/quit")
def quit_app():
    """退出桌面应用（仅桌面端有效；浏览器访问时无操作）。"""
    if os.environ.get("PAPERBUDDY_DESKTOP") != "1":
        raise HTTPException(400, "仅在桌面应用中可用")
    import threading

    def _exit() -> None:
        import time

        time.sleep(0.4)
        os._exit(0)

    threading.Thread(target=_exit, daemon=True).start()
    return {"ok": True}


@router.get("/settings")
def get_settings():
    return {
        "arxiv_categories": settings.categories,
        "venues": settings.venue_list,
        "feed_window_days": settings.feed_window_days,
        "source_cache_minutes": settings.source_cache_minutes,
        "ai_enabled": settings.ai_enabled,
        "ai_ready": settings.ai_ready,
        "llm_key_set": bool(settings.llm_api_key),
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "llm_model_reasoning": settings.llm_model_reasoning,
        "data_dir": str(settings.data_path),
    }
