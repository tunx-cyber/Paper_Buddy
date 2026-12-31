"""推送流推荐（规则版）：在线候选池 + 排除已看/已隐藏 + 时间衰减/兴趣/随机探索 + 推荐理由。"""
from __future__ import annotations

import math
import random
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models import utcnow
from ..repositories import library as library_repo
from . import sources

MAX_PAGES = 2


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def reasons_for(paper: dict, affinity: dict[str, float], explore: bool) -> str:
    label = paper.get("venue") or paper.get("primary_category") or "在线论文"
    if explore:
        return f"随机探索 · {label}"
    if affinity.get(label, 0) >= 1:
        return f"你常看的 {label}"
    return f"最新 · {label}"


def pick(db: Session, n: int = 6) -> list[tuple[dict, str]]:
    """从在线源挑选下一批推送卡片。返回 [(paper_dict, 推荐理由)]。"""
    n = max(1, min(20, n))
    excluded = library_repo.seen_ids(db)

    candidates: list[dict] = []
    seen_titles: set[str] = set()
    for page in range(1, MAX_PAGES + 1):
        pool = sources.feed_candidates(page)
        fresh = []
        for p in pool:
            if p["id"] in excluded:
                continue
            key = sources._norm_title(p["title"])
            if key in seen_titles:
                continue
            seen_titles.add(key)
            fresh.append(p)
        candidates.extend(fresh)
        if len(candidates) >= n * 2:
            break
    if not candidates:
        return []

    affinity = library_repo.category_affinity(db)
    now = utcnow()
    scored: list[tuple[float, dict, bool]] = []
    for p in candidates:
        dt = p.get("published_at")
        age_days = 30.0
        if isinstance(dt, datetime):
            age_days = max(0.0, (now - _as_utc(dt)).total_seconds() / 86400)
        recency = math.exp(-age_days / 21.0)
        label = p.get("venue") or p.get("primary_category") or ""
        aff = min(1.0, affinity.get(label, 0) / 5.0)
        explore = random.random() < 0.2
        score = recency * 0.6 + aff * 0.5 + (random.gauss(0, 0.35) if explore else 0.0)
        scored.append((score, p, explore))
    scored.sort(key=lambda x: x[0], reverse=True)

    # 同一 venue 最多占一半，保证多样性
    picked: list[tuple[dict, str]] = []
    label_count: dict[str, int] = {}
    limit_per_label = max(2, (n + 1) // 2)
    for _, p, explore in scored:
        label = p.get("venue") or p.get("primary_category") or ""
        if label_count.get(label, 0) >= limit_per_label:
            continue
        label_count[label] = label_count.get(label, 0) + 1
        picked.append((p, reasons_for(p, affinity, explore)))
        if len(picked) >= n:
            break
    return picked
