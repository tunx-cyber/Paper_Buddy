"""搜索编排：arXiv 在线搜索（写入本地库）或本地 FTS 搜索。"""
from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from ..crawlers import arxiv
from ..repositories import papers as papers_repo
from .serializers import paper_card

log = logging.getLogger("paperbuddy.search")

MAX_ONLINE_TOTAL = 2000


def search(db: Session, q: str, limit: int = 20, offset: int = 0, online: bool = False) -> dict:
    q = (q or "").strip()
    if not q:
        return {"cards": [], "total": 0, "has_more": False, "source": "none"}
    limit = max(1, min(20, limit))
    offset = max(0, offset)

    if online:
        try:
            entries, total = arxiv.fetch_search(q, offset, limit)
            papers = _save_entries(db, entries)
            cards = [paper_card(db, p) for p in papers]
            has_more = bool(cards) and offset + len(cards) < min(total, MAX_ONLINE_TOTAL)
            return {
                "cards": cards,
                "total": min(total, MAX_ONLINE_TOTAL),
                "has_more": has_more,
                "source": "arxiv",
            }
        except Exception as e:  # noqa: BLE001
            log.warning("online arxiv search failed: %s", e)
            res = _local(db, q, limit, offset)
            res["notice"] = f"arXiv 在线搜索失败（{e}），已显示本地结果"
            return res

    return _local(db, q, limit, offset)


def _save_entries(db: Session, entries: list[dict]):
    papers = []
    for d in entries:
        res, p = papers_repo.upsert(db, d)
        if res in ("new", "updated"):
            papers_repo.index_paper(db, p)
        papers.append(p)
    db.commit()
    return papers


def _local(db: Session, q: str, limit: int, offset: int) -> dict:
    papers, total = papers_repo.local_search(db, q, limit, offset)
    cards = [paper_card(db, p) for p in papers]
    return {
        "cards": cards,
        "total": total,
        "has_more": offset + len(cards) < total,
        "source": "local",
    }
