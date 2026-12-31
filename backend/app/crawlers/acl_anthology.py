"""ACL Anthology 客户端：爬取 ACL / EMNLP / NAACL / EACL 等会议论文集。

流程：事件页（/events/{slug}-{year}/）找卷 → 卷的 .bib（标题/作者/链接）→
摘要按需从单篇论文页抓取（带内存缓存）。

网站没有官方 API，解析依赖其稳定的 HTML/BibTeX 结构。
"""
from __future__ import annotations

import logging
import re
import time
from datetime import datetime, timezone

from ..config import settings
from . import venues

log = logging.getLogger("paperbuddy.acl")

BASE = "https://aclanthology.org"
UA = {"User-Agent": "PaperBuddy/0.1 (local use)"}

_vol_cache: dict[str, tuple[float, list[dict]]] = {}
_abs_cache: dict[str, str] = {}
_TTL = 6 * 3600.0


def _http_get(url: str, timeout: float = 15.0) -> str:
    import httpx

    time.sleep(0.2)
    with httpx.Client(timeout=timeout, headers=UA, follow_redirects=True) as c:
        r = c.get(url)
        r.raise_for_status()
        return r.text


# 各会议常见的卷名后缀（避免每次请求慢/不稳定的会议事件页）
VOLUME_SUFFIXES: dict[str, list[str]] = {
    "acl": ["long", "short", "main"],
    "emnlp": ["main", "long"],
    "naacl": ["long", "main", "short"],
    "eacl": ["long", "main"],
    "coling": ["main"],
}


def _candidate_volumes(slug: str, year: int) -> list[str]:
    suffixes = VOLUME_SUFFIXES.get(slug, ["long", "main"])
    return [f"{year}.{slug}-{s}" for s in suffixes] + [f"{year}.{slug}"]


def _parse_bib(text: str) -> list[dict]:
    """解析 ACL Anthology 的 BibTeX（只取标题、作者、URL、年份）。"""
    entries: list[dict] = []
    blocks = re.split(r"\n(?=@)", text)
    for b in blocks:
        if not b.lstrip().startswith("@inproceedings"):
            continue
        m_url = re.search(r"url\s*=\s*\"(https?://[^\"]+)\"", b)
        m_title = re.search(r"title\s*=\s*\"(.*?)\",\n", b, re.S)
        if not m_url or not m_title:
            continue
        title = re.sub(r"[{}]", "", re.sub(r"\s+", " ", m_title.group(1))).strip()
        authors: list[str] = []
        m_author = re.search(r"author\s*=\s*\"(.*?)\",\n", b, re.S)
        if m_author:
            raw = re.sub(r"\s+", " ", m_author.group(1)).strip()
            authors = [a.strip() for a in raw.split(" and ") if a.strip()]
            authors = [_flip_name(a) for a in authors]
        if title.lower() in ("front matter", "") or "front matter" in title.lower():
            continue
        entries.append({"url": m_url.group(1).strip(), "title": title, "authors": authors})
    return entries


def _flip_name(name: str) -> str:
    """"Zhang, Zhengxin" → "Zhengxin Zhang"。"""
    if "," in name:
        last, first = [x.strip() for x in name.split(",", 1)]
        return f"{first} {last}".strip()
    return name


def _volume_papers(slug: str, venue_key: str, year: int) -> list[dict]:
    key = f"{slug}/{venue_key}/{year}"
    hit = _vol_cache.get(key)
    if hit and time.time() - hit[0] < _TTL:
        return hit[1]
    papers: list[dict] = []
    vlabel = f"{venues.label(venue_key)} {year}"
    for vol in _candidate_volumes(slug, year):
        try:
            bib = _http_get(f"{BASE}/volumes/{vol}.bib", timeout=20)
        except Exception as e:  # noqa: BLE001
            log.debug("fetch bib failed %s: %s", vol, e)
            continue
        for e in _parse_bib(bib):
            pid = e["url"].rstrip("/").rsplit("/", 1)[-1]
            if not pid:
                continue
            papers.append(
                {
                    "id": f"acl:{pid}",
                    "source": "acl",
                    "venue": vlabel,
                    "title": e["title"],
                    "abstract": "",
                    "abstract_clean": "",
                    "authors": e["authors"],
                    "categories": [vlabel],
                    "primary_category": vlabel,
                    "comment": None,
                    "url": e["url"],
                    "pdf_url": e["url"].rstrip("/") + ".pdf",
                    "published_at": datetime(year, 1, 1, tzinfo=timezone.utc),
                    "updated_at": datetime(year, 1, 1, tzinfo=timezone.utc),
                }
            )
    _vol_cache[key] = (time.time(), papers)
    return papers


def fetch_recent(venue_key: str, page: int = 1, per_page: int = 25) -> tuple[list[dict], bool]:
    """取该会议最近一届的论文（可能多个卷），按 BIB 顺序分页。"""
    v = venues.get(venue_key)
    if not v or not v.get("acl"):
        return [], False
    slug = v["acl"]
    papers: list[dict] = []
    this_year = datetime.now(timezone.utc).year
    for year in (this_year, this_year - 1, this_year - 2):
        papers = _volume_papers(slug, slug, year)
        if papers:
            break
    start = max(0, (page - 1) * per_page)
    chunk = papers[start : start + per_page]
    has_more = start + per_page < len(papers)
    return chunk, has_more


def fetch_abstract(paper_id: str, url: str | None = None) -> str:
    """按需抓取单篇论文摘要（ACL Anthology 的 bib 不含摘要）。"""
    if paper_id in _abs_cache:
        return _abs_cache[paper_id]
    if not url:
        url = f"{BASE}/{paper_id.replace('acl:', '')}/"
    try:
        html = _http_get(url)
    except Exception as e:  # noqa: BLE001
        log.debug("fetch abstract failed %s: %s", url, e)
        return ""
    m = re.search(r'<div class="card-body acl-abstract">(.*?)</div>\s*</div>', html, re.S)
    text = ""
    if m:
        block = re.sub(r"<script.*?</script>", " ", m.group(1), flags=re.S)
        block = re.sub(r"<[^>]+>", " ", block)
        block = re.sub(r"\s+", " ", block).strip()
        block = re.sub(r"^Abstract\s*", "", block)
        text = block
    _abs_cache[paper_id] = text
    return text


def search(q: str, per_page: int = 20) -> tuple[list[dict], int]:
    """在最近一届会议论文集内做简单关键词匹配（无官方搜索接口）。"""
    from .arxiv import clean_text

    words = [w.lower() for w in re.findall(r"\w+", q or "") if len(w) > 1]
    if not words:
        return [], 0
    papers: list[dict] = []
    for key in settings.venue_list:
        v = venues.get(key)
        if not v or not v.get("acl"):
            continue
        chunk, _ = fetch_recent(key, page=1, per_page=2000)
        for p in chunk:
            text = (p["title"] + " " + " ".join(p["authors"])).lower()
            if all(w in text for w in words):
                papers.append(p)
    out = papers[:per_page]
    for p in out:
        if not p.get("abstract_clean"):
            ab = fetch_abstract(p["id"], p["url"])
            p["abstract"] = ab
            p["abstract_clean"] = clean_text(ab)
    return out, len(papers)
