"""系统相关接口：状态、同步、配置。"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..repositories import papers as papers_repo
from ..services import sync as sync_service

router = APIRouter(tags=["system"])


@router.get("/status")
def status(db: Session = Depends(get_db)):
    latest = papers_repo.latest_published(db)
    return {
        "papers": papers_repo.count(db),
        "latest_published": latest.isoformat() if latest else None,
        "categories": settings.categories,
        "window_days": settings.sync_window_days,
        "ai_enabled": settings.ai_enabled,
        "ai_ready": settings.ai_ready,
        "llm_model": settings.llm_model,
        "sync": sync_service.status(),
    }


@router.post("/sync")
def sync(bg: BackgroundTasks):
    if sync_service.status().get("running"):
        return {"ok": True, "running": True}
    bg.add_task(sync_service.sync)
    return {"ok": True, "started": True}


@router.get("/settings")
def get_settings():
    return {
        "categories": settings.categories,
        "window_days": settings.sync_window_days,
        "sync_times": settings.sync_time_list,
        "ai_enabled": settings.ai_enabled,
        "ai_ready": settings.ai_ready,
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "llm_model_reasoning": settings.llm_model_reasoning,
        "data_dir": str(settings.data_path),
    }
