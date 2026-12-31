"""把在线论文按需写入本地库（只在用户喜欢/收藏/文件夹/笔记/AI 时调用）。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import Paper
from ..repositories import papers as papers_repo
from ..schemas import PaperIn


class PaperNotStored(ValueError):
    pass


def payload_to_data(p: PaperIn) -> dict:
    data = p.model_dump()
    data.pop("paper", None)
    if not data.get("abstract_clean"):
        data["abstract_clean"] = data.get("abstract") or ""
    if not data.get("updated_at"):
        data["updated_at"] = data["published_at"]
    if not data.get("source"):
        data["source"] = "online"
    return data


def ensure_stored(db: Session, data: dict) -> Paper:
    """如果不在本地库则写入并建 FTS 索引；已存在则直接返回。"""
    existing = papers_repo.get(db, data["id"])
    if existing:
        return existing
    paper = Paper(**data)
    db.add(paper)
    db.flush()
    papers_repo.index_paper(db, paper)
    db.commit()
    return paper


def ensure_from_payload(db: Session, paper_id: str, payload: PaperIn | None) -> Paper:
    existing = papers_repo.get(db, paper_id)
    if existing:
        return existing
    if payload is None or payload.id != paper_id:
        raise PaperNotStored("论文不在本地库中，请在请求里附带论文数据（paper）")
    return ensure_stored(db, payload_to_data(payload))
