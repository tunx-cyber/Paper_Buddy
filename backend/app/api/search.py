"""搜索接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..services import search as search_service

router = APIRouter(tags=["search"])


@router.get("/search")
def search(
    q: str, limit: int = 20, offset: int = 0, online: bool = False, db: Session = Depends(get_db)
):
    return search_service.search(db, q, limit=limit, offset=offset, online=online)
