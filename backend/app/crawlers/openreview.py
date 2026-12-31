"""OpenReview 官方 API 客户端（ICLR / NeurIPS / ICML）。

注意：OpenReview 对部分网络环境启用了人机验证（HTTP 403），
此时调用方应降级到 OpenAlex（见 services/sources.py）。
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone

from ..config import settings
from . import venues

log = logging.getLogger("paperbuddy.openreview")

BASE = "https://api2.openreview.net/notes"
UA = {"User-Agent": "PaperBuddy/0.1 (local use)"}


def _venue_years() -> list[int]:
    y = datetime.now(timezone.utc).year
    return [y, y - 1, y - 2]


def fetch_recent(venue_key: str, page: int = 1, per_page: int = 25) -> tuple[list[dict], bool]:
    """抓取最近一届会议的投稿（按 API offset/limit 分页）。"""
    import httpx

    v = venues.get(venue_key)
    if not v or not v.get("openreview"):
        return [], False
    offset = max(0, (page - 1) * per_page)
    for year in _venue_years():
        venueid = v["openreview"].format(year=year)
        with httpx.Client(timeout=30, headers=UA) as c:
            r = c.get(
                BASE,
                params={
                    "content.venueid": venueid,
                    "offset": offset,
                    "limit": per_page,
                    "sort": "number:desc",
                },
            )
            if r.status_code == 404:
                continue
            r.raise_for_status()
            data = r.json()
        notes = data.get("notes") or []
        if not notes:
            continue
        papers = [p for p in (_parse_note(n, v["label"], year) for n in notes) if p]
        has_more = len(notes) >= per_page
        return papers, has_more
    return [], False


def _parse_note(note: dict, label: str, year: int) -> dict | None:
    content = note.get("content") or {}

    def val(key: str):
        v = content.get(key)
        if isinstance(v, dict):
            return v.get("value")
        return v

    title = (val("title") or "").strip()
    nid = note.get("id") or note.get("forum")
    if not title or not nid:
        return None
    abstract = val("abstract") or ""
    authors = val("authors") or []
    keywords = val("keywords") or []
    from .arxiv import clean_text

    published = datetime.fromtimestamp(note.get("cdate", 0) / 1000 or 0, tz=timezone.utc) if note.get(
        "cdate"
    ) else datetime(year, 1, 1, tzinfo=timezone.utc)
    return {
        "id": f"openreview:{nid}",
        "source": "openreview",
        "venue": f"{label} {year}",
        "title": title,
        "abstract": abstract,
        "abstract_clean": clean_text(abstract),
        "authors": authors if isinstance(authors, list) else [str(authors)],
        "categories": keywords if isinstance(keywords, list) else [],
        "primary_category": label,
        "comment": None,
        "url": f"https://openreview.net/forum?id={nid}",
        "pdf_url": f"https://openreview.net/pdf?id={nid}",
        "published_at": published,
        "updated_at": published,
    }


def fetch_venue(venue_key: str, page: int = 1, per_page: int = 25) -> tuple[list[dict], bool]:
    try:
        return fetch_recent(venue_key, page, per_page)
    except Exception as e:  # noqa: BLE001
        log.info("openreview unavailable for %s (%s), will fall back", venue_key, e)
        return [], False


def available() -> bool:
    """OpenReview API 是否可直连（探测一次，结果缓存）。"""
    global _available
    if _available is not None:
        return _available
    try:
        fetch_recent(settings.venue_list[0] if settings.venue_list else "iclr", page=1, per_page=1)
        _available = True
    except Exception:  # noqa: BLE001
        _available = False
    return _available


_available: bool | None = None
