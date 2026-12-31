"""推送流推荐（MVP 规则版）：关注分类 + 时间窗口 + 行为兴趣 + 随机探索。"""
from __future__ import annotations

import math
import random
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Paper, utcnow
from ..repositories import library as library_repo
from ..repositories import papers as papers_repo


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def reasons_for(paper: Paper, affinity: dict[str, float], explore: bool) -> str:
    cat = paper.primary_category or "arXiv"
    if explore:
        return f"随机探索 · {cat}"
    if affinity.get(cat, 0) >= 1:
        return f"你常看的 {cat}"
    return f"最新 · {cat}"


def pick(db: Session, n: int = 6) -> list[tuple[Paper, str]]:
    """挑选下一批推送卡片，返回 [(paper, 推荐理由)]。"""
    n = max(1, min(20, n))
    excluded = library_repo.seen_ids(db)
    candidates = papers_repo.candidates(db, settings.categories, settings.sync_window_days)
    papers = [p for p in candidates if p.id not in excluded]
    if not papers:
        return []

    affinity = library_repo.category_affinity(db)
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

    # 同一主分类最多占一半，保证多样性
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
