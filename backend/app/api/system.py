"""系统相关接口：状态与配置。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..repositories import papers as papers_repo
from ..schemas import LlmSettingsIn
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
    }


@router.put("/settings/llm")
def update_llm(body: LlmSettingsIn):
    return appconfig.update_llm_settings(
        api_key=body.api_key,
        base_url=body.base_url,
        model=body.model,
        reasoning_model=body.reasoning_model,
    )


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
