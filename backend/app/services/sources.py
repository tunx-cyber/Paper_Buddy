"""在线论文源聚合：推送候选池与在线搜索（多源合并、去重、内存缓存、失败降级）。

不写数据库：论文只有在用户喜欢/收藏/放入文件夹/记笔记/发起 AI 时才落库（见 services/library.py）。
"""
from __future__ import annotations

import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from ..config import settings
from ..crawlers import acl_anthology, arxiv, openalex, openreview, venues

log = logging.getLogger("paperbuddy.sources")

_lock = threading.Lock()
_cache: dict[str, tuple[float, list[dict], bool]] = {}
# 最近返回给前端的论文（供配图按 id 查找、避免重复请求）
_recent: dict[str, dict] = {}
_recent_order: list[str] = []
_RECENT_MAX = 500


def remember(papers: list[dict]) -> None:
    for p in papers:
        pid = p["id"]
        if pid not in _recent:
            _recent_order.append(pid)
        _recent[pid] = p
    while len(_recent_order) > _RECENT_MAX:
        old = _recent_order.pop(0)
        _recent.pop(old, None)


def recent_paper(pid: str) -> dict | None:
    return _recent.get(pid)


def _norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (t or "").lower())[:120]


def _fetch(src: str, arg: str, page: int, per_page: int) -> tuple[list[dict], bool]:
    """单个源的一页结果（带内存缓存）。src: arxiv | venue。"""
    key = f"{src}:{arg}:{page}:{per_page}"
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < settings.source_cache_minutes * 60:
        return hit[1], hit[2]
    papers: list[dict] = []
    has_more = False
    try:
        if src == "arxiv":
            cats = [c for c in arg.split("+") if c]
            papers = arxiv.fetch_recent_categories(
                cats, start=(page - 1) * per_page, max_results=per_page
            )
            has_more = len(papers) >= per_page
        else:
            papers, has_more = _fetch_venue(arg, page, per_page)
    except Exception as e:  # noqa: BLE001
        log.warning("source fetch failed %s/%s: %s", src, arg, e)
    with _lock:
        _cache[key] = (time.time(), papers, has_more)
    return papers, has_more


def _fetch_venue(venue_key: str, page: int, per_page: int) -> tuple[list[dict], bool]:
    """顶会/顶刊：OpenAlex 为主（稳定、带摘要）；OpenReview 直连；ACL Anthology 兜底。"""
    v = venues.get(venue_key)
    if not v:
        return [], False
    if v.get("openalex"):
        try:
            papers, more = openalex.fetch_venue(venue_key, page, per_page)
            if papers:
                return papers, more
        except Exception as e:  # noqa: BLE001
            log.warning("openalex failed for %s: %s", venue_key, e)
    if v.get("openreview") and openreview.available():
        papers, more = openreview.fetch_venue(venue_key, page, per_page)
        if papers:
            return papers, more
    if v.get("acl"):
        return acl_anthology.fetch_recent(venue_key, page, per_page)
    return [], False


# ---------------------------------------------------------------- 推送候选池
def _pool(page: int, per_page: int = 30) -> list[dict]:
    """并行抓取各源的一页，合并去重（按标题）。"""
    tasks: list[tuple[str, str, int]] = []
    if settings.categories:
        tasks.append(("arxiv", "+".join(settings.categories), per_page))
    for vk in settings.venue_list:
        tasks.append(("venue", vk, min(per_page, 25)))

    items: list[dict] = []
    with ThreadPoolExecutor(max_workers=len(tasks) or 1) as ex:
        futures = [ex.submit(_fetch, src, arg, page, per) for src, arg, per in tasks]
        for fut in futures:
            try:
                papers, _ = fut.result()
                items.extend(papers)
            except Exception as e:  # noqa: BLE001
                log.warning("pool fetch failed: %s", e)

    seen_titles: set[str] = set()
    out: list[dict] = []
    for p in items:
        key = _norm_title(p["title"])
        if not key or key in seen_titles:
            continue
        seen_titles.add(key)
        out.append(p)
    return out


def _within_window(paper: dict) -> bool:
    """arXiv 论文按 FEED_WINDOW_DAYS 过滤；会议论文按年发布，保留。"""
    if paper.get("source") != "arxiv":
        return True
    dt = paper.get("published_at")
    if not isinstance(dt, datetime):
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt >= datetime.now(timezone.utc) - timedelta(days=settings.feed_window_days)


def feed_candidates(page: int) -> list[dict]:
    pool = [p for p in _pool(page) if _within_window(p)]
    remember(pool)
    return pool


# ---------------------------------------------------------------- 在线搜索
def search_online(q: str, limit: int, offset: int) -> dict:
    """并行查询 arXiv 与 OpenAlex（顶会顶刊），按标题去重后交错合并。"""
    page = offset // limit + 1
    per = limit
    results: list[tuple[str, list[dict], int]] = []

    try:
        arxiv_entries, arxiv_total = arxiv.fetch_search(q, start=offset, max_results=per)
        results.append(("arXiv", arxiv_entries, arxiv_total))
    except Exception as e:  # noqa: BLE001
        log.warning("arxiv search failed: %s", e)

    try:
        oa_papers, oa_total = openalex.search(q, page=page, per_page=per)
        results.append(("OpenAlex", oa_papers, oa_total))
    except Exception as e:  # noqa: BLE001
        log.warning("openalex search failed: %s", e)

    # 交错合并去重
    seen_titles: set[str] = set()
    merged: list[dict] = []
    idx = 0
    while len(merged) < limit and any(idx < len(r[1]) for r in results):
        for _, items, _ in results:
            if idx < len(items):
                p = items[idx]
                key = _norm_title(p["title"])
                if key and key not in seen_titles:
                    seen_titles.add(key)
                    merged.append(p)
                if len(merged) >= limit:
                    break
        idx += 1

    remember(merged)
    total = sum(min(t, 2000) for _, _, t in results)
    has_more = any(offset + per < min(t, 2000) for _, _, t in results)
    return {"cards": merged, "total": min(total, 4000), "has_more": has_more}


def enrich(papers: list[dict], max_fetch: int = 6) -> None:
    """给缺摘要的论文（ACL Anthology）补摘要；结果写入内存缓存。"""
    fetched = 0
    for p in papers:
        if p.get("abstract_clean") or fetched >= max_fetch:
            continue
        if p.get("source") == "acl":
            ab = acl_anthology.fetch_abstract(p["id"], p.get("url"))
            if ab:
                p["abstract"] = ab
                p["abstract_clean"] = arxiv.clean_text(ab)
            fetched += 1


def cache_size() -> int:
    return len(_cache)


def clear_cache() -> None:
    with _lock:
        _cache.clear()
