"""推送流与行为事件接口（论文在线获取，不落库）。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..repositories import library as library_repo
from ..repositories import papers as papers_repo
from ..schemas import EventIn
from ..services import feed as feed_service
from ..services import figures
from ..services import library as library_service
from ..services import sources
from ..services.serializers import paper_card

log = logging.getLogger("paperbuddy.api.feed")

router = APIRouter(tags=["feed"])

FLAG_EVENTS = {
    "like": ("liked", True),
    "unlike": ("liked", False),
    "save": ("saved", True),
    "unsave": ("saved", False),
    "hide": ("hidden", True),
    "unhide": ("hidden", False),
}
# 需要把论文写入本地库的事件（用户主动操作）
STORE_ON_EVENTS = {"like", "save", "hide"}


@router.get("/feed")
def feed(n: int = 6, bg: BackgroundTasks = None, db: Session = Depends(get_db)):
    picked = feed_service.pick(db, n)
    papers = [p for p, _ in picked]
    if papers:
        sources.enrich(papers)  # 给缺摘要的源补摘要（如 ACL Anthology）
        library_repo.add_shown_events(db, [p["id"] for p in papers])
        sources.remember(papers)
    cards = [paper_card(db, p, reason) for p, reason in picked]
    if bg is not None:
        for p in papers:
            if not figures.cached(p["id"]):
                bg.add_task(figures.ensure, p)
    message = ""
    if not picked:
        message = "暂时没有更多论文了，可点击刷新或稍后再试"
    return {"cards": cards, "message": message}


@router.post("/events")
def add_event(e: EventIn, db: Session = Depends(get_db)):
    if e.kind in STORE_ON_EVENTS:
        try:
            library_service.ensure_from_payload(db, e.paper_id, e.paper)
        except library_service.PaperNotStored as ex:
            raise HTTPException(400, str(ex)) from ex
    elif e.kind in ("unlike", "unsave", "unhide"):
        if papers_repo.get(db, e.paper_id) is None:
            return {"ok": True}
    library_repo.add_event(db, e.paper_id, e.kind)
    if e.kind in FLAG_EVENTS:
        field, value = FLAG_EVENTS[e.kind]
        library_repo.set_flag(db, e.paper_id, field, value)
    return {"ok": True}


@router.post("/seen/reset")
def reset_seen(db: Session = Depends(get_db)):
    library_repo.reset_seen(db)
    return {"ok": True}
