"""响应序列化：把论文数据（ORM 或在线的 dict）转换为前端卡片结构。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import Paper
from ..repositories import cache as cache_repo
from ..repositories import library as library_repo


def _iso(dt: datetime | str | None) -> str:
    if dt is None:
        return ""
    if isinstance(dt, str):
        return dt
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def orm_to_data(paper: Paper) -> dict:
    return {
        "id": paper.id,
        "source": paper.source,
        "venue": paper.venue,
        "title": paper.title,
        "abstract": paper.abstract,
        "abstract_clean": paper.abstract_clean,
        "authors": paper.authors or [],
        "categories": paper.categories or [],
        "primary_category": paper.primary_category,
        "comment": paper.comment,
        "url": paper.url,
        "pdf_url": paper.pdf_url,
        "published_at": paper.published_at,
        "updated_at": paper.updated_at,
    }


def paper_card(db: Session, data: dict, reason: str | None = None) -> dict:
    """data 可来自在线源，也可来自 ORM（先经 orm_to_data 转换）。"""
    pid = data["id"]
    inter = library_repo.get_interaction(db, pid)
    folders = library_repo.paper_folders(db, pid)
    return {
        "id": pid,
        "source": data.get("source") or "online",
        "venue": data.get("venue"),
        "title": data["title"],
        "abstract": data.get("abstract") or "",
        "abstract_clean": data.get("abstract_clean") or data.get("abstract") or "",
        "abstract_zh": cache_repo.get_translation(db, pid, "abstract", "zh"),
        "authors": data.get("authors") or [],
        "categories": data.get("categories") or [],
        "primary_category": data.get("primary_category"),
        "comment": data.get("comment"),
        "url": data.get("url") or "",
        "pdf_url": data.get("pdf_url") or "",
        "published_at": _iso(data.get("published_at")),
        "updated_at": _iso(data.get("updated_at") or data.get("published_at")),
        "figure": f"/api/figure/{pid}",
        "liked": bool(inter and inter.liked),
        "saved": bool(inter and inter.saved),
        "hidden": bool(inter and inter.hidden),
        "note": inter.note if inter else None,
        "folders": [{"id": f.id, "name": f.name} for f in folders],
        "has_glance": cache_repo.get_analysis(db, pid, "glance") is not None,
        "has_credibility": cache_repo.get_analysis(db, pid, "credibility") is not None,
        "reason": reason,
    }
