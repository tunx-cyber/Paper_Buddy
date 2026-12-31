"""文件夹接口。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..db import get_db
from ..repositories import library as library_repo
from ..schemas import FolderIn, FolderPaperIn
from ..services import library as library_service

router = APIRouter(prefix="/folders", tags=["folders"])


@router.get("")
def list_folders(db: Session = Depends(get_db)):
    return {
        "folders": [
            {"id": f.id, "name": f.name, "count": cnt}
            for f, cnt in library_repo.list_folders(db)
        ]
    }


@router.post("")
def create_folder(body: FolderIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "文件夹名不能为空")
    if library_repo.get_folder_by_name(db, name):
        raise HTTPException(409, "文件夹已存在")
    f = library_repo.create_folder(db, name)
    return {"id": f.id, "name": f.name, "count": 0}


@router.delete("/{fid}")
def delete_folder(fid: int, db: Session = Depends(get_db)):
    folder = library_repo.get_folder(db, fid)
    if not folder:
        raise HTTPException(404, "文件夹不存在")
    library_repo.delete_folder(db, folder)
    return {"ok": True}


@router.post("/{fid}/papers")
def add_to_folder(fid: int, body: FolderPaperIn, db: Session = Depends(get_db)):
    if not library_repo.get_folder(db, fid):
        raise HTTPException(404, "文件夹不存在")
    try:
        library_service.ensure_from_payload(db, body.paper_id, body.paper)
    except library_service.PaperNotStored as ex:
        raise HTTPException(400, str(ex)) from ex
    library_repo.add_to_folder(db, fid, body.paper_id)
    return {"ok": True}


@router.delete("/{fid}/papers/{pid:path}")
def remove_from_folder(fid: int, pid: str, db: Session = Depends(get_db)):
    library_repo.remove_from_folder(db, fid, pid)
    return {"ok": True}
