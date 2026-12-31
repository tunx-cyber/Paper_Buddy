"""论文详情、配图与笔记接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..repositories import cache as cache_repo
from ..repositories import library as library_repo
from ..schemas import NoteIn
from ..services import figures
from ..services.serializers import paper_card
from .deps import paper_or_404

router = APIRouter(tags=["papers"])


@router.get("/papers/{pid:path}")
def paper_detail(pid: str, db: Session = Depends(get_db)):
    p = paper_or_404(db, pid)
    card = paper_card(db, p)
    card["glance"] = cache_repo.get_analysis(db, pid, "glance")
    card["credibility"] = cache_repo.get_analysis(db, pid, "credibility")
    return card


@router.get("/figure/{pid:path}")
def paper_figure(pid: str, db: Session = Depends(get_db)):
    p = paper_or_404(db, pid)
    path = figures.ensure(p)
    if not path:
        raise HTTPException(404, "figure not available")
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


@router.post("/papers/{pid:path}/note")
def set_note(pid: str, body: NoteIn, db: Session = Depends(get_db)):
    paper_or_404(db, pid)
    note = library_repo.set_note(db, pid, (body.note or "").strip() or None)
    return {"ok": True, "note": note}
