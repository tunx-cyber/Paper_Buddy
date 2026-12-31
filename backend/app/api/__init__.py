"""API 路由汇总。"""
from __future__ import annotations

from fastapi import APIRouter

from . import ai, feed, folders, library, papers, search, system

router = APIRouter(prefix="/api")
router.include_router(system.router)
router.include_router(feed.router)
router.include_router(papers.router)
router.include_router(search.router)
router.include_router(ai.router)
router.include_router(folders.router)
router.include_router(library.router)

__all__ = ["router"]
