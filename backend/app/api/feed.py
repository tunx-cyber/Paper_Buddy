"""推送流与行为事件接口。"""
from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..repositories import library as library_repo
from ..repositories import papers as papers_repo
from ..schemas import EventIn
from ..services import feed as feed_service
from ..services import figures
from ..services.serializers import paper_card

router = APIRouter(tags=["feed"])

FLAG_EVENTS = {
    "like": ("liked", True),
    "unlike": ("liked", False),
    "save": ("saved", True),
    "unsave": ("saved", False),
    "hide": ("hidden", True),
    "unhide": ("hidden", False),
}


@router.get("/feed")
def feed(n: int = 6, bg: BackgroundTasks = None, db: Session = Depends(get_db)):
    picked = feed_service.pick(db, n)
    library_repo.add_shown_events(db, [p.id for p, _ in picked])
    cards = [paper_card(db, p, reason) for p, reason in picked]
    if bg is not None:
        for p, _ in picked:
            if not figures.cached(p.id):
                bg.add_task(figures.ensure, p)
    message = ""
    if not picked:
        message = "尚未抓取论文，请点击同步" if papers_repo.count(db) == 0 else "本时间窗口内的论文已刷完"
    return {"cards": cards, "message": message}


@router.post("/events")
def add_event(e: EventIn, db: Session = Depends(get_db)):
    if papers_repo.get(db, e.paper_id) is None:
        raise HTTPException(404, "paper not found")
    library_repo.add_event(db, e.paper_id, e.kind)
    if e.kind in FLAG_EVENTS:
        field, value = FLAG_EVENTS[e.kind]
        library_repo.set_flag(db, e.paper_id, field, value)
    return {"ok": True}


@router.post("/seen/reset")
def reset_seen(db: Session = Depends(get_db)):
    library_repo.reset_seen(db)
    return {"ok": True}
