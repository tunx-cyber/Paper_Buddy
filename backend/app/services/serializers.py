"""响应序列化：把 ORM 对象转换为前端使用的卡片结构。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Paper
from ..repositories import cache as cache_repo
from ..repositories import library as library_repo


def _iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def paper_card(db: Session, paper: Paper, reason: str | None = None) -> dict:
    inter = library_repo.get_interaction(db, paper.id)
    folders = library_repo.paper_folders(db, paper.id)
    return {
        "id": paper.id,
        "source": paper.source,
        "title": paper.title,
        "abstract": paper.abstract,
        "abstract_clean": paper.abstract_clean,
        "abstract_zh": cache_repo.get_translation(db, paper.id, "abstract", "zh"),
        "authors": paper.authors or [],
        "categories": paper.categories or [],
        "primary_category": paper.primary_category,
        "comment": paper.comment,
        "url": paper.url,
        "pdf_url": paper.pdf_url,
        "published_at": _iso(paper.published_at),
        "updated_at": _iso(paper.updated_at),
        "figure": f"/api/figure/{paper.id}",
        "liked": bool(inter and inter.liked),
        "saved": bool(inter and inter.saved),
        "hidden": bool(inter and inter.hidden),
        "note": inter.note if inter else None,
        "folders": [{"id": f.id, "name": f.name} for f in folders],
        "has_glance": cache_repo.get_analysis(db, paper.id, "glance") is not None,
        "has_credibility": cache_repo.get_analysis(db, paper.id, "credibility") is not None,
        "reason": reason,
    }
