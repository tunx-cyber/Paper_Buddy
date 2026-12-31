"""论文详情、配图与笔记接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..repositories import cache as cache_repo
from ..repositories import library as library_repo
from ..repositories import papers as papers_repo
from ..schemas import NoteIn
from ..services import figures
from ..services import library as library_service
from ..services import pdf as pdf_service
from ..services import sources
from ..services.serializers import orm_to_data, paper_card
from .deps import paper_or_404

router = APIRouter(tags=["papers"])


@router.get("/papers/{pid:path}")
def paper_detail(pid: str, db: Session = Depends(get_db)):
    p = paper_or_404(db, pid)
    card = paper_card(db, orm_to_data(p))
    card["glance"] = cache_repo.get_analysis(db, pid, "glance")
    card["credibility"] = cache_repo.get_analysis(db, pid, "credibility")
    return card


@router.get("/figure/{pid:path}")
def paper_figure(pid: str, db: Session = Depends(get_db)):
    # 已在本地库的论文用完整元数据；在线卡片用内存中的最近记录
    stored = papers_repo.get(db, pid)
    target = orm_to_data(stored) if stored else sources.recent_paper(pid)
    if target is None:
        raise HTTPException(404, "figure not available")
    path = figures.ensure(target)
    if not path:
        raise HTTPException(404, "figure not available")
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


@router.get("/pdf/{pid:path}")
def paper_pdf(pid: str, db: Session = Depends(get_db)):
    """返回论文 PDF 文件（不存在则下载缓存），供内置 PDF 阅读器使用。"""
    stored = papers_repo.get(db, pid)
    target = orm_to_data(stored) if stored else sources.recent_paper(pid)
    if target is None:
        raise HTTPException(404, "pdf not available")
    try:
        path = pdf_service.download_pdf(target)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"下载 PDF 失败: {e}") from e
    return FileResponse(path, media_type="application/pdf", headers={"Cache-Control": "max-age=86400"})


@router.post("/papers/{pid:path}/note")
def set_note(pid: str, body: NoteIn, db: Session = Depends(get_db)):
    try:
        library_service.ensure_from_payload(db, pid, body.paper)
    except library_service.PaperNotStored as ex:
        raise HTTPException(400, str(ex)) from ex
    note = library_repo.set_note(db, pid, (body.note or "").strip() or None)
    return {"ok": True, "note": note}
