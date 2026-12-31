"""搜索编排：在线（arXiv + 顶会顶刊）/ 本地库 FTS。"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from ..repositories import papers as papers_repo
from . import sources
from .serializers import paper_card

log = logging.getLogger("paperbuddy.search")


def search(db: Session, q: str, limit: int = 20, offset: int = 0, online: bool = False) -> dict:
    q = (q or "").strip()
    if not q:
        return {"cards": [], "total": 0, "has_more": False, "source": "none"}
    limit = max(1, min(20, limit))
    offset = max(0, offset)

    if online:
        try:
            res = sources.search_online(q, limit, offset)
            papers = res["cards"]
            sources.enrich(papers)
            cards = [paper_card(db, p) for p in papers]
            return {
                "cards": cards,
                "total": res["total"],
                "has_more": res["has_more"],
                "source": "online",
            }
        except Exception as e:  # noqa: BLE001
            log.warning("online search failed: %s", e)
            res = _library(db, q, limit, offset)
            res["notice"] = f"在线搜索失败（{e}），已显示个人库结果"
            return res

    return _library(db, q, limit, offset)


def _library(db: Session, q: str, limit: int, offset: int) -> dict:
    papers, total = papers_repo.local_search(db, q, limit, offset)
    from .serializers import orm_to_data

    cards = [paper_card(db, orm_to_data(p)) for p in papers]
    return {
        "cards": cards,
        "total": total,
        "has_more": offset + len(cards) < total,
        "source": "library",
    }
