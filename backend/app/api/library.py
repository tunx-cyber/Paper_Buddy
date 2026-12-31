"""个人库与导出接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..repositories import library as library_repo
from ..services import export as export_service
from ..services.serializers import orm_to_data, paper_card

router = APIRouter(tags=["library"])

EXPORT_FORMATS = {
    "bibtex": ("text/plain; charset=utf-8", "paperbuddy.bib", export_service.bibtex),
    "markdown": ("text/markdown; charset=utf-8", "paperbuddy.md", export_service.markdown),
    "json": ("application/json; charset=utf-8", "paperbuddy.json", export_service.as_json),
}


@router.get("/library")
def library(kind: str = "all", db: Session = Depends(get_db)):
    papers = library_repo.library_papers(db, kind)
    return {"cards": [paper_card(db, orm_to_data(p)) for p in papers]}


@router.get("/export")
def export(kind: str = "all", format: str = "bibtex", db: Session = Depends(get_db)):
    if format not in EXPORT_FORMATS:
        raise HTTPException(400, "format 必须为 bibtex / markdown / json")
    media, filename, render = EXPORT_FORMATS[format]
    papers = library_repo.library_papers(db, kind)
    if format == "json":
        body = "[\n" + ",\n".join(render(p) for p in papers) + "\n]"
    else:
        sep = "\n\n" if format == "markdown" else "\n"
        body = sep.join(render(p) for p in papers)
    return PlainTextResponse(
        body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )
