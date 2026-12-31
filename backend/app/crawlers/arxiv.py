"""arXiv API 客户端：请求、限速、把 Atom 条目解析为纯数据（不碰数据库）。

API 文档: https://info.arxiv.org/help/api/user-manual.html
礼貌限速：每 3 秒最多 1 次请求。
"""
from __future__ import annotations

import re
import time
from datetime import datetime, timezone

API = "https://export.arxiv.org/api/query"
PAGE_SIZE = 200
MIN_INTERVAL = 3.0
UA = {"User-Agent": "PaperBuddy/0.1 (local use)"}

_last_request = 0.0


def _throttle() -> None:
    global _last_request
    wait = MIN_INTERVAL - (time.time() - _last_request)
    if wait > 0:
        time.sleep(min(wait, MIN_INTERVAL))
    _last_request = time.time()


def clean_text(s: str) -> str:
    """去掉 LaTeX 命令、压缩空白，得到可读的纯文本。"""
    s = s or ""
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\\[a-zA-Z]+\*?(?:\[[^\]]*\])?(?:\{([^{}]*)\})?", lambda m: m.group(1) or "", s)
    s = s.replace("$", "")
    return s.strip()


def _entry_id(entry) -> str | None:
    m = re.search(r"arxiv\.org/abs/([^v\s]+)", entry.get("id", ""))
    return m.group(1) if m else None


def parse_entry(entry) -> dict | None:
    """Atom entry -> 入库用的 dict。"""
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
        "venue": "arXiv",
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


def _query(params: dict) -> str:
    import httpx

    _throttle()
    with httpx.Client(timeout=60, headers=UA) as c:
        r = c.get(API, params=params)
        r.raise_for_status()
    return r.text


def fetch_category(category: str, start: int = 0, page_size: int = PAGE_SIZE) -> list[dict]:
    """按发布时间倒序抓取某分类的一页论文。"""
    import feedparser

    xml = _query(
        {
            "search_query": f"cat:{category}",
            "start": start,
            "max_results": page_size,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
    )
    feed = feedparser.parse(xml)
    return [d for d in (parse_entry(e) for e in feed.entries) if d]


def fetch_recent_categories(
    categories: list[str], start: int = 0, max_results: int = 30
) -> list[dict]:
    """一次请求抓取多个分类的最新论文（按提交时间倒序）。"""
    import feedparser

    if not categories:
        return []
    query = " OR ".join(f"cat:{c}" for c in categories)
    xml = _query(
        {
            "search_query": query,
            "start": start,
            "max_results": max_results,
            "sortBy": "submittedDate",
            "sortOrder": "descending",
        }
    )
    feed = feedparser.parse(xml)
    return [d for d in (parse_entry(e) for e in feed.entries) if d]


def build_search_query(q: str) -> str:
    """把用户输入转成 arXiv search_query（词之间 AND，支持引号短语）。"""
    terms = [t for t in re.findall(r'"[^"]+"|\S+', q or "") if t.strip()]
    parts: list[str] = []
    for raw in terms[:8]:
        t = raw.strip('"').strip().replace('"', "")
        if not t:
            continue
        parts.append(f'all:"{t}"' if " " in t else f"all:{t}")
    return " AND ".join(parts) if parts else f"all:{re.sub(r'[^\\w]+', ' ', q).strip()}"


def fetch_search(q: str, start: int = 0, max_results: int = 20) -> tuple[list[dict], int]:
    """按相关性搜索。返回 (entries, total_results)。"""
    import feedparser

    xml = _query(
        {
            "search_query": build_search_query(q),
            "start": max(0, start),
            "max_results": max(1, min(50, max_results)),
            "sortBy": "relevance",
            "sortOrder": "descending",
        }
    )
    feed = feedparser.parse(xml)
    try:
        total = int(feed.feed.get("opensearch_totalresults") or 0)
    except (TypeError, ValueError):
        total = len(feed.entries)
    entries = [d for d in (parse_entry(e) for e in feed.entries) if d]
    return entries, total
