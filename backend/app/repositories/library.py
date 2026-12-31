"""个人库仓储：交互（喜欢/收藏/隐藏/笔记）、事件、文件夹与库查询。"""
from __future__ import annotations

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from ..models import Event, Folder, FolderPaper, Interaction, Paper, utcnow


# ---------------------------------------------------------------- interactions / events
def get_interaction(db: Session, paper_id: str) -> Interaction | None:
    return db.get(Interaction, paper_id)


def ensure_interaction(db: Session, paper_id: str) -> Interaction:
    inter = db.get(Interaction, paper_id)
    if not inter:
        inter = Interaction(paper_id=paper_id)
        db.add(inter)
    return inter


def set_flag(db: Session, paper_id: str, field: str, value: bool) -> None:
    inter = ensure_interaction(db, paper_id)
    setattr(inter, field, value)
    inter.updated_at = utcnow()
    db.commit()


def set_note(db: Session, paper_id: str, note: str | None) -> str | None:
    inter = ensure_interaction(db, paper_id)
    inter.note = note
    inter.updated_at = utcnow()
    db.commit()
    return inter.note


def add_event(db: Session, paper_id: str, kind: str) -> None:
    db.add(Event(paper_id=paper_id, kind=kind))
    db.commit()


def add_shown_events(db: Session, paper_ids: list[str]) -> None:
    now = utcnow()
    for pid in paper_ids:
        db.add(Event(paper_id=pid, kind="shown", created_at=now))
    db.commit()


def reset_seen(db: Session) -> None:
    db.execute(delete(Event).where(Event.kind == "shown"))
    db.commit()


def seen_ids(db: Session) -> set[str]:
    """已展示过或不感兴趣的论文 id。"""
    shown = set(db.execute(select(Event.paper_id).where(Event.kind == "shown")).scalars())
    hidden = set(
        db.execute(select(Interaction.paper_id).where(Interaction.hidden.is_(True))).scalars()
    )
    return shown | hidden


def category_affinity(db: Session) -> dict[str, float]:
    """用户喜欢/收藏论文的主分类计数，作为兴趣权重。"""
    rows = db.execute(
        select(Paper.primary_category, func.count())
        .join(Interaction, Interaction.paper_id == Paper.id)
        .where((Interaction.liked.is_(True)) | (Interaction.saved.is_(True)))
        .group_by(Paper.primary_category)
    ).all()
    return {cat: float(cnt) for cat, cnt in rows if cat}


# ---------------------------------------------------------------- folders
def list_folders(db: Session) -> list[tuple[Folder, int]]:
    """返回 (folder, paper_count) 列表，按名称排序。"""
    folders = db.execute(select(Folder).order_by(Folder.name)).scalars().all()
    out: list[tuple[Folder, int]] = []
    for f in folders:
        cnt = db.execute(
            select(func.count()).select_from(FolderPaper).where(FolderPaper.folder_id == f.id)
        ).scalar_one()
        out.append((f, cnt))
    return out


def get_folder(db: Session, folder_id: int) -> Folder | None:
    return db.get(Folder, folder_id)


def get_folder_by_name(db: Session, name: str) -> Folder | None:
    return db.execute(select(Folder).where(Folder.name == name)).scalar_one_or_none()


def create_folder(db: Session, name: str) -> Folder:
    f = Folder(name=name)
    db.add(f)
    db.commit()
    return f


def delete_folder(db: Session, folder: Folder) -> None:
    db.delete(folder)
    db.commit()


def add_to_folder(db: Session, folder_id: int, paper_id: str) -> None:
    exists = db.execute(
        select(FolderPaper).where(
            FolderPaper.folder_id == folder_id, FolderPaper.paper_id == paper_id
        )
    ).scalar_one_or_none()
    if not exists:
        db.add(FolderPaper(folder_id=folder_id, paper_id=paper_id))
        db.commit()


def remove_from_folder(db: Session, folder_id: int, paper_id: str) -> None:
    db.execute(
        delete(FolderPaper).where(
            FolderPaper.folder_id == folder_id, FolderPaper.paper_id == paper_id
        )
    )
    db.commit()


def paper_folders(db: Session, paper_id: str) -> list[Folder]:
    return list(
        db.execute(
            select(Folder)
            .join(FolderPaper, FolderPaper.folder_id == Folder.id)
            .where(FolderPaper.paper_id == paper_id)
            .order_by(Folder.name)
        ).scalars()
    )


# ---------------------------------------------------------------- library views
def library_papers(db: Session, kind: str) -> list[Paper]:
    """kind: all | liked | saved | note | hidden | folder:<id>。"""
    if kind == "all":
        q = (
            select(Paper)
            .join(Interaction, Interaction.paper_id == Paper.id)
            .where(
                (Interaction.liked.is_(True))
                | (Interaction.saved.is_(True))
                | (Interaction.hidden.is_(True))
                | (Interaction.note.is_not(None))
            )
            .order_by(Interaction.updated_at.desc())
        )
    elif kind in ("liked", "saved", "hidden"):
        col = {"liked": Interaction.liked, "saved": Interaction.saved, "hidden": Interaction.hidden}[
            kind
        ]
        q = (
            select(Paper)
            .join(Interaction, Interaction.paper_id == Paper.id)
            .where(col.is_(True))
            .order_by(Interaction.updated_at.desc())
        )
    elif kind == "note":
        q = (
            select(Paper)
            .join(Interaction, Interaction.paper_id == Paper.id)
            .where(Interaction.note.is_not(None), Interaction.note != "")
            .order_by(Interaction.updated_at.desc())
        )
    elif kind.startswith("folder:"):
        try:
            fid = int(kind.split(":", 1)[1])
        except ValueError:
            return []
        q = (
            select(Paper)
            .join(FolderPaper, FolderPaper.paper_id == Paper.id)
            .where(FolderPaper.folder_id == fid)
            .order_by(FolderPaper.created_at.desc())
        )
    else:
        return []
    return list(db.execute(q).scalars().all())
