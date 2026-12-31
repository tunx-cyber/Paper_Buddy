"""同步编排：按分类分页抓取 arXiv → 入库 → 更新 FTS。"""
from __future__ import annotations

import logging
from datetime import timedelta

from ..config import settings
from ..crawlers import arxiv
from ..db import SessionLocal
from ..models import utcnow
from ..repositories import papers as papers_repo

log = logging.getLogger("paperbuddy.sync")

_state = {"running": False, "fetched": 0, "new": 0, "updated": 0, "message": ""}


def status() -> dict:
    return dict(_state)


def sync(categories: list[str] | None = None, window_days: int | None = None) -> dict:
    """抓取给定分类最近 window_days 天的论文（可重复执行，按 id 幂等 upsert）。"""
    cats = categories or settings.categories
    days = window_days or settings.sync_window_days
    cutoff = utcnow() - timedelta(days=days)

    _state.update(running=True, fetched=0, new=0, updated=0, message=f"开始抓取 {', '.join(cats)}")
    db = SessionLocal()
    try:
        for cat in cats:
            page = 0
            while True:
                entries = arxiv.fetch_category(cat, start=page * arxiv.PAGE_SIZE)
                if not entries:
                    break
                oldest = None
                for d in entries:
                    oldest = d["published_at"]
                    res, paper = papers_repo.upsert(db, d)
                    _state["fetched"] += 1
                    if res == "new":
                        _state["new"] += 1
                    elif res == "updated":
                        _state["updated"] += 1
                    if res in ("new", "updated"):
                        papers_repo.index_paper(db, paper)
                db.commit()
                if oldest is None or oldest < cutoff or len(entries) < arxiv.PAGE_SIZE:
                    break
                page += 1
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
