"""论文仓储：papers 表读写、FTS5 索引与检索。"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..models import Analysis, Paper, Translation


def as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get(db: Session, paper_id: str) -> Paper | None:
    return db.get(Paper, paper_id)


def count(db: Session) -> int:
    return db.execute(select(func.count()).select_from(Paper)).scalar_one()


def latest_published(db: Session) -> datetime | None:
    return db.execute(select(func.max(Paper.published_at))).scalar_one_or_none()


def upsert(db: Session, data: dict) -> tuple[str, Paper]:
    """按 arXiv id 写入或更新。返回 ('new' | 'updated' | 'same', Paper)。"""
    p = db.get(Paper, data["id"])
    if p is None:
        p = Paper(**data)
        db.add(p)
        db.flush()
        return "new", p
    if data["updated_at"] > as_utc(p.updated_at):
        text_changed = (data["title"] != p.title) or (data["abstract_clean"] != p.abstract_clean)
        for k, v in data.items():
            setattr(p, k, v)
        if text_changed:
            db.execute(delete(Translation).where(Translation.paper_id == p.id))
            db.execute(delete(Analysis).where(Analysis.paper_id == p.id))
        return "updated", p
    return "same", p


# ---------------------------------------------------------------- FTS
def index_paper(db: Session, p: Paper) -> None:
    db.execute(text("DELETE FROM papers_fts WHERE paper_id = :pid"), {"pid": p.id})
    db.execute(
        text(
            "INSERT INTO papers_fts(paper_id, title, abstract_clean, authors_text) "
            "VALUES (:pid, :t, :a, :au)"
        ),
        {"pid": p.id, "t": p.title, "a": p.abstract_clean, "au": ", ".join(p.authors or [])},
    )


def rebuild_fts(db: Session) -> None:
    """全量重建 FTS 索引。"""
    rows = db.execute(select(Paper)).scalars().all()
    db.execute(text("DELETE FROM papers_fts"))
    for p in rows:
        index_paper(db, p)
    db.commit()


def fts_count(db: Session) -> int:
    return db.execute(text("SELECT COUNT(*) FROM papers_fts")).scalar_one()


def ensure_fts_synced(db: Session) -> bool:
    """FTS 与论文表数量不一致时重建。返回是否重建过。"""
    if count(db) != fts_count(db):
        rebuild_fts(db)
        return True
    return False


def fts_query(q: str) -> str:
    tokens = [t.replace('"', "") for t in q.split() if t.strip()]
    return " ".join(f'"{t}"*' for t in tokens)


def local_search(db: Session, q: str, limit: int, offset: int) -> tuple[list[Paper], int]:
    """本地全文检索（FTS5 BM25，失败回退 LIKE）。返回 (papers, total)。"""
    try:
        total = db.execute(
            text("SELECT count(*) FROM papers_fts WHERE papers_fts MATCH :q"),
            {"q": fts_query(q)},
        ).scalar_one()
        ids = list(
            db.execute(
                text(
                    "SELECT paper_id FROM papers_fts WHERE papers_fts MATCH :q "
                    "ORDER BY bm25(papers_fts) LIMIT :lim OFFSET :off"
                ),
                {"q": fts_query(q), "lim": limit, "off": offset},
            ).scalars()
        )
    except Exception:  # noqa: BLE001
        like = f"%{q}%"
        cond = (Paper.title.ilike(like)) | (Paper.abstract_clean.ilike(like))
        total = db.execute(select(func.count()).select_from(Paper).where(cond)).scalar_one()
        ids = list(db.execute(select(Paper.id).where(cond).limit(limit).offset(offset)).scalars())
    papers = [p for p in (db.get(Paper, i) for i in ids) if p]
    return papers, total


def prune_unused(db: Session) -> int:
    """删除本地库中用户不关心的论文（未喜欢/收藏/隐藏/笔记/加入文件夹的），保持本地库精简。"""
    from ..models import FolderPaper, Interaction

    keep: set[str] = set()
    keep.update(
        db.execute(
            select(Interaction.paper_id).where(
                (Interaction.liked.is_(True))
                | (Interaction.saved.is_(True))
                | (Interaction.hidden.is_(True))
                | (Interaction.note.is_not(None) & (Interaction.note != ""))
            )
        ).scalars()
    )
    keep.update(db.execute(select(FolderPaper.paper_id)).scalars())
    # 有 AI 分析/翻译缓存的论文也保留（用户已对其触发过 AI）
    keep.update(db.execute(select(Analysis.paper_id)).scalars())
    keep.update(db.execute(select(Translation.paper_id)).scalars())

    all_ids = list(db.execute(select(Paper.id)).scalars())
    to_delete = [pid for pid in all_ids if pid not in keep]
    for i in range(0, len(to_delete), 200):
        chunk = to_delete[i : i + 200]
        db.execute(delete(Paper).where(Paper.id.in_(chunk)))
    if to_delete:
        db.commit()
        rebuild_fts(db)
    return len(to_delete)
