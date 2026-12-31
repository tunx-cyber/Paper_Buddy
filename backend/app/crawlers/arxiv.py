"""arXiv 抓取（官方 Atom API）。

文档: https://info.arxiv.org/help/api/user-manual.html
礼貌限速: 每 3 秒最多 1 次请求。
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Analysis, Paper, Translation, utcnow

log = logging.getLogger("paperbuddy.arxiv")

API = "https://export.arxiv.org/api/query"
PAGE = 200
MIN_INTERVAL = 3.0

_last_request = 0.0

_state = {"running": False, "fetched": 0, "new": 0, "updated": 0, "message": ""}


def status() -> dict:
    return dict(_state)


def clean_text(s: str) -> str:
    s = s or ""
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{([^{}]*)\})?", lambda m: m.group(1) or "", s)
    s = s.replace("$", "")
    return s.strip()


def _entry_id(entry) -> str | None:
    m = re.search(r"arxiv\.org/abs/([^v\s]+)", entry.get("id", ""))
    return m.group(1) if m else None


def _parse_entry(entry) -> dict | None:
    pid = _entry_id(entry)
    if not pid:
        return None
    pdf = ""
    for link in entry.get("links", []):
        if link.get("title") == "pdf" or link.get("type") == "application/pdf":
            pdf = link.get("href", "")
    if not pdf:
        pdf = f"https://arxiv.org/pdf/{pid}"
    published = datetime(*entry.published_parsed[:6], tzinfo=timezone.utc)
    updated = datetime(*entry.updated_parsed[:6], tzinfo=timezone.utc)
    cats = [t["term"] for t in entry.get("tags", []) if t.get("term")]
    primary = entry.get("arxiv_primary_category", {}).get("term") or (cats[0] if cats else None)
    return {
        "id": pid,
        "source": "arxiv",
        "title": clean_text(entry.get("title", "")),
        "abstract": (entry.get("summary", "") or "").strip(),
        "abstract_clean": clean_text(entry.get("summary", "")),
        "authors": [a.get("name", "") for a in entry.get("authors", []) if a.get("name")],
        "categories": cats,
        "primary_category": primary,
        "comment": clean_text(entry.get("arxiv_comment", "")) or None,
        "url": f"https://arxiv.org/abs/{pid}",
        "pdf_url": pdf,
        "published_at": published,
        "updated_at": updated,
    }


def _fetch(cat: str, start: int) -> str:
    global _last_request
    wait = MIN_INTERVAL - (time.time() - _last_request)
    if wait > 0:
        time.sleep(wait)
    import httpx

    params = {
        "search_query": f"cat:{cat}",
        "start": start,
        "max_results": PAGE,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }
    with httpx.Client(timeout=60, headers={"User-Agent": "PaperBuddy/0.1 (local use)"}) as c:
        r = c.get(API, params=params)
        r.raise_for_status()
    _last_request = time.time()
    return r.text


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _upsert(db: Session, data: dict) -> tuple[str, Paper]:
    """返回 ('new' | 'updated' | 'same', paper)。"""
    p = db.get(Paper, data["id"])
    if p is None:
        p = Paper(**data)
        db.add(p)
        db.flush()
        return "new", p
    if data["updated_at"] > _as_utc(p.updated_at):
        text_changed = (data["title"] != p.title) or (data["abstract_clean"] != p.abstract_clean)
        for k, v in data.items():
            setattr(p, k, v)
        if text_changed:
            db.execute(delete(Translation).where(Translation.paper_id == p.id))
            db.execute(delete(Analysis).where(Analysis.paper_id == p.id))
        return "updated", p
    return "same", p


def _index_paper(db: Session, p: Paper) -> None:
    db.execute(text("DELETE FROM papers_fts WHERE paper_id = :pid"), {"pid": p.id})
    db.execute(
        text(
            "INSERT INTO papers_fts(paper_id, title, abstract_clean, authors_text) "
            "VALUES (:pid, :t, :a, :au)"
        ),
        {"pid": p.id, "t": p.title, "a": p.abstract_clean, "au": ", ".join(p.authors or [])},
    )


def sync(categories: list[str] | None = None, window_days: int | None = None) -> dict:
    """抓取给定分类最近 window_days 天的论文。"""
    from ..db import SessionLocal

    cats = categories or settings.categories
    days = window_days or settings.sync_window_days
    cutoff = utcnow() - timedelta(days=days)

    _state.update(running=True, fetched=0, new=0, updated=0, message=f"开始抓取 {', '.join(cats)}")
    db = SessionLocal()
    try:
        for cat in cats:
            start = 0
            while True:
                import feedparser

                xml = _fetch(cat, start)
                feed = feedparser.parse(xml)
                entries = feed.entries
                if not entries:
                    break
                oldest = None
                for e in entries:
                    d = _parse_entry(e)
                    if not d:
                        continue
                    oldest = d["published_at"]
                    res, paper = _upsert(db, d)
                    _state["fetched"] += 1
                    if res == "new":
                        _state["new"] += 1
                    elif res == "updated":
                        _state["updated"] += 1
                    if res in ("new", "updated"):
                        _index_paper(db, paper)
                db.commit()
                if oldest is None or oldest < cutoff or len(entries) < PAGE:
                    break
                start += PAGE
            _state["message"] = f"已抓取 {cat}，共 {_state['fetched']} 篇"
            log.info(_state["message"])
        _state["message"] = f"完成：新增 {_state['new']}，更新 {_state['updated']}"
    except Exception as e:  # noqa: BLE001
        db.rollback()
        _state["message"] = f"失败：{e}"
        log.exception("arxiv sync failed")
    finally:
        db.close()
        _state["running"] = False
    return status()


def rebuild_fts(db: Session) -> None:
    """全量重建 FTS 索引（启动自检 / 修复时用）。"""
    rows = db.execute(select(Paper)).scalars().all()
    db.execute(text("DELETE FROM papers_fts"))
    for p in rows:
        db.execute(
            text(
                "INSERT INTO papers_fts(paper_id, title, abstract_clean, authors_text) "
                "VALUES (:pid, :t, :a, :au)"
            ),
            {"pid": p.id, "t": p.title, "a": p.abstract_clean, "au": ", ".join(p.authors or [])},
        )
    db.commit()


# ---------------------------------------------------------------- 在线搜索
def build_search_query(q: str) -> str:
    """把用户输入转成 arXiv API 的 search_query（词之间 AND，支持引号短语）。"""
    terms = [t for t in re.findall(r'"[^"]+"|\S+', q or "") if t.strip()]
    parts: list[str] = []
    for raw in terms[:8]:
        t = raw.strip('"').strip()
        if not t:
            continue
        t = t.replace('"', "")
        parts.append(f'all:"{t}"' if " " in t else f"all:{t}")
    return " AND ".join(parts) if parts else f"all:{re.sub(r'[^\w]+', ' ', q).strip()}"


def search(q: str, start: int = 0, max_results: int = 20) -> tuple[list[dict], int]:
    """调用 arXiv API 按相关性搜索。返回 (entries, total_results)。"""
    import feedparser
    import httpx

    global _last_request
    wait = MIN_INTERVAL - (time.time() - _last_request)
    if wait > 0:
        time.sleep(min(wait, MIN_INTERVAL))
    params = {
        "search_query": build_search_query(q),
        "start": max(0, start),
        "max_results": max(1, min(50, max_results)),
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    with httpx.Client(timeout=60, headers={"User-Agent": "PaperBuddy/0.1 (local use)"}) as c:
        r = c.get(API, params=params)
        r.raise_for_status()
    _last_request = time.time()
    feed = feedparser.parse(r.text)
    raw_total = feed.feed.get("opensearch_totalresults") or 0
    try:
        total = int(raw_total)
    except (TypeError, ValueError):
        total = len(feed.entries)
    entries = [d for d in (_parse_entry(e) for e in feed.entries) if d]
    return entries, total


def save_entries(db: Session, entries: list[dict]) -> list[Paper]:
    """把搜索结果写入数据库并更新 FTS 索引，返回 Paper 列表（保持原顺序）。"""
    papers: list[Paper] = []
    for d in entries:
        res, p = _upsert(db, d)
        if res in ("new", "updated"):
            _index_paper(db, p)
        papers.append(p)
    db.commit()
    return papers
