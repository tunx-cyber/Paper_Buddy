"""缓存仓储：翻译与 AI 分析结果。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Analysis, Translation


# ---------------------------------------------------------------- translations
def get_translation(db: Session, paper_id: str, field: str, lang: str) -> str | None:
    return db.execute(
        select(Translation.text).where(
            Translation.paper_id == paper_id,
            Translation.field == field,
            Translation.target_lang == lang,
        )
    ).scalar_one_or_none()


def save_translation(
    db: Session, paper_id: str, field: str, lang: str, text: str, model: str | None
) -> None:
    row = db.execute(
        select(Translation).where(
            Translation.paper_id == paper_id,
            Translation.field == field,
            Translation.target_lang == lang,
        )
    ).scalar_one_or_none()
    if row:
        row.text, row.model = text, model
    else:
        db.add(
            Translation(
                paper_id=paper_id, field=field, target_lang=lang, text=text, model=model
            )
        )
    db.commit()


# ---------------------------------------------------------------- analyses
def get_analysis(db: Session, paper_id: str, kind: str) -> str | None:
    return db.execute(
        select(Analysis.result).where(Analysis.paper_id == paper_id, Analysis.kind == kind)
    ).scalar_one_or_none()


def save_analysis(db: Session, paper_id: str, kind: str, result: str, model: str) -> None:
    row = db.execute(
        select(Analysis).where(Analysis.paper_id == paper_id, Analysis.kind == kind)
    ).scalar_one_or_none()
    if row:
        row.result, row.model = result, model
    else:
        db.add(Analysis(paper_id=paper_id, kind=kind, result=result, model=model))
    db.commit()
