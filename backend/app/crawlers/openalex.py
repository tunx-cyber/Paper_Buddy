"""OpenAlex 客户端：按顶会/顶刊（source id）抓取论文、跨会议搜索。

用于 ICLR / NeurIPS / ICML / CVPR / ACL / EMNLP / TPAMI 等
（OpenAlex 收录了会议 proceedings 与期刊，并提供摘要与开放获取 PDF 链接）。
API: https://docs.openalex.org/
"""
from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone

from ..config import settings
from . import venues

log = logging.getLogger("paperbuddy.openalex")

BASE = "https://api.openalex.org/works"
UA = {"User-Agent": "PaperBuddy/0.1 (local use; mailto:paperbuddy@example.com)"}
MIN_INTERVAL = 0.3
_last = 0.0


def _throttle() -> None:
    global _last
    wait = MIN_INTERVAL - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    _last = time.time()


def _get(params: dict) -> dict:
    import httpx

    p = dict(params)
    if settings.openalex_api_key:
        p["api_key"] = settings.openalex_api_key
    _throttle()
    with httpx.Client(timeout=30, headers=UA) as c:
        r = c.get(BASE, params=p)
        r.raise_for_status()
        return r.json()


def _abstract(inverted: dict | None) -> str:
    """把 OpenAlex 的 abstract_inverted_index 还原为文本。"""
    if not inverted:
        return ""
    positions: list[tuple[int, str]] = []
    for word, idxs in inverted.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort()
    return " ".join(w for _, w in positions)


def _short_id(work_id: str) -> str:
    return work_id.rsplit("/", 1)[-1] if work_id else ""


def _parse_work(w: dict, venue_label: str | None = None) -> dict | None:
    wid = _short_id(w.get("id", ""))
    title = (w.get("title") or "").strip()
    if not wid or not title:
        return None
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    venue = venue_label or src.get("display_name") or "OpenAlex"
    date_str = w.get("publication_date") or f"{w.get('publication_year', 2000)}-01-01"
    try:
        published = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    except ValueError:
        published = datetime(int(w.get("publication_year") or 2000), 1, 1, tzinfo=timezone.utc)
    pdf_url = loc.get("pdf_url") or (w.get("best_oa_location") or {}).get("pdf_url") or ""
    landing = loc.get("landing_page_url") or w.get("doi") or f"https://openalex.org/{wid}"
    authors = [
        a["author"]["display_name"]
        for a in (w.get("authorships") or [])
        if a.get("author", {}).get("display_name")
    ]
    abstract = _abstract(w.get("abstract_inverted_index"))
    from .arxiv import clean_text

    return {
        "id": f"openalex:{wid}",
        "source": "openalex",
        "venue": venue,
        "title": title,
        "abstract": abstract,
        "abstract_clean": clean_text(abstract),
        "authors": authors,
        "categories": [venue],
        "primary_category": venue,
        "comment": None,
        "url": landing,
        "pdf_url": pdf_url or landing,
        "published_at": published,
        "updated_at": published,
    }


def fetch_venue(venue_key: str, page: int = 1, per_page: int = 25) -> tuple[list[dict], bool]:
    """按顶会/顶刊抓取近期论文。返回 (papers, has_more)。"""
    v = venues.get(venue_key)
    if not v or not v.get("openalex"):
        return [], False
    since = (datetime.now(timezone.utc) - timedelta(days=540)).strftime("%Y-%m-%d")
    flt = f"primary_location.source.id:{'|'.join(v['openalex'])},from_publication_date:{since}"
    data = _get(
        {
            "filter": flt,
            "sort": "publication_date:desc",
            "per-page": per_page,
            "page": max(1, page),
        }
    )
    results = data.get("results") or []
    papers = [p for p in (_parse_work(w, v["label"]) for w in results) if p]
    meta = data.get("meta") or {}
    has_more = bool(papers) and page * per_page < (meta.get("count") or 0)
    return papers, has_more


def search(
    q: str, page: int = 1, per_page: int = 20, venue_keys: list[str] | None = None
) -> tuple[list[dict], int]:
    """跨所配置的顶会/顶刊搜索。返回 (papers, total)。"""
    keys = venue_keys if venue_keys is not None else settings.venue_list
    ids = venues.all_openalex_source_ids(keys)
    if not ids:
        return [], 0
    params = {
        "search": q,
        "filter": f"primary_location.source.id:{'|'.join(ids)}",
        "per-page": per_page,
        "page": max(1, page),
    }
    data = _get(params)
    results = data.get("results") or []
    papers = [p for p in (_parse_work(w) for w in results) if p]
    total = (data.get("meta") or {}).get("count") or 0
    return papers, int(total)
