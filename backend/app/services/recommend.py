"""MVP 推荐：关注分类 + 时间窗口 + 行为兴趣 + 随机探索；每条带「为何推荐」。"""
from __future__ import annotations

import math
import random
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Event, Folder, FolderPaper, Interaction, Paper, utcnow


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def seen_ids(db: Session) -> set[str]:
    shown = set(db.execute(select(Event.paper_id).where(Event.kind == "shown")).scalars())
    hidden = set(
        db.execute(select(Interaction.paper_id).where(Interaction.hidden.is_(True))).scalars()
    )
    return shown | hidden


def category_affinity(db: Session) -> dict[str, float]:
    """统计用户喜欢/收藏论文的分类，作为兴趣权重。"""
    rows = db.execute(
        select(Paper.primary_category, func.count())
        .join(Interaction, Interaction.paper_id == Paper.id)
        .where((Interaction.liked.is_(True)) | (Interaction.saved.is_(True)))
        .group_by(Paper.primary_category)
    ).all()
    return {cat: float(cnt) for cat, cnt in rows if cat}


def reasons_for(paper: Paper, affinity: dict[str, float], explore: bool) -> str:
    cat = paper.primary_category or "arXiv"
    if explore:
        return f"随机探索 · {cat}"
    if affinity.get(cat, 0) >= 1:
        return f"你常看的 {cat}"
    return f"最新 · {cat}"


def pick(db: Session, n: int = 6) -> list[tuple[Paper, str]]:
    n = max(1, min(20, n))
    excluded = seen_ids(db)
    cutoff = utcnow() - timedelta(days=settings.sync_window_days)
    cats = settings.categories

    stmt = select(Paper).where(Paper.published_at >= cutoff)
    if cats:
        stmt = stmt.where(Paper.primary_category.in_(cats))
    papers = [
        p for p in db.execute(stmt).scalars().all() if p.id not in excluded
    ]
    if not papers:
        return []

    affinity = category_affinity(db)
    now = utcnow()
    scored: list[tuple[float, Paper, bool]] = []
    for p in papers:
        age_days = max(0.0, (now - _as_utc(p.published_at)).total_seconds() / 86400)
        recency = math.exp(-age_days / 14.0)
        aff = min(1.0, affinity.get(p.primary_category or "", 0) / 5.0)
        explore = random.random() < 0.2
        score = recency * 0.7 + aff * 0.5 + (random.gauss(0, 0.35) if explore else 0.0)
        scored.append((score, p, explore))
    scored.sort(key=lambda x: x[0], reverse=True)

    # 简单多样性：同一主分类最多占一半
    picked: list[tuple[Paper, str]] = []
    cat_count: dict[str, int] = {}
    limit_per_cat = max(2, (n + 1) // 2)
    for _, p, explore in scored:
        cat = p.primary_category or ""
        if cat_count.get(cat, 0) >= limit_per_cat:
            continue
        cat_count[cat] = cat_count.get(cat, 0) + 1
        picked.append((p, reasons_for(p, affinity, explore)))
        if len(picked) >= n:
            break
    return picked


def card(db: Session, paper: Paper, reason: str | None = None) -> dict:
    inter = db.get(Interaction, paper.id)
    folders = db.execute(
        select(Folder.id, Folder.name)
        .join(FolderPaper, FolderPaper.folder_id == Folder.id)
        .where(FolderPaper.paper_id == paper.id)
    ).all()
    from .analyze import get_analysis
    from ..models import Translation

    tr = db.execute(
        select(Translation.text).where(
            Translation.paper_id == paper.id, Translation.field == "abstract"
        )
    ).scalar_one_or_none()
    return {
        "id": paper.id,
        "source": paper.source,
        "title": paper.title,
        "abstract": paper.abstract,
        "abstract_clean": paper.abstract_clean,
        "abstract_zh": tr,
        "authors": paper.authors or [],
        "categories": paper.categories or [],
        "primary_category": paper.primary_category,
        "comment": paper.comment,
        "url": paper.url,
        "pdf_url": paper.pdf_url,
        "published_at": _as_utc(paper.published_at).isoformat(),
        "updated_at": _as_utc(paper.updated_at).isoformat(),
        "figure": f"/api/figure/{paper.id}",
        "liked": bool(inter and inter.liked),
        "saved": bool(inter and inter.saved),
        "hidden": bool(inter and inter.hidden),
        "note": inter.note if inter else None,
        "folders": [{"id": f.id, "name": f.name} for f in folders],
        "has_glance": get_analysis(db, paper.id, "glance") is not None,
        "has_credibility": get_analysis(db, paper.id, "credibility") is not None,
        "reason": reason,
    }
