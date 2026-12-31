"""API 公共依赖与工具。"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ..models import Paper
from ..repositories import papers as papers_repo


def paper_or_404(db: Session, paper_id: str) -> Paper:
    p = papers_repo.get(db, paper_id)
    if p is None:
        raise HTTPException(404, "paper not found")
    return p
