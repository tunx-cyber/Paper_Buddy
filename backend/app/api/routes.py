"""HTTP API。"""
from __future__ import annotations

import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
import json
from typing import Iterator

from fastapi.responses import FileResponse, PlainTextResponse, StreamingResponse
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from ..config import settings
from ..crawlers import arxiv
from ..db import SessionLocal, get_db
from ..models import Event, Folder, FolderPaper, Interaction, Paper, utcnow
from ..schemas import AnalyzeIn, EventIn, FolderIn, FolderPaperIn, NoteIn, TranslateIn
from ..services import analyze as analyze_svc
from ..services import export as export_svc
from ..services import figures, llm, recommend, translate

router = APIRouter(prefix="/api")
log = logging.getLogger("paperbuddy.api")


def _paper_or_404(db: Session, pid: str) -> Paper:
    p = db.get(Paper, pid)
    if not p:
        raise HTTPException(404, "paper not found")
    return p


def _interaction(db: Session, pid: str) -> Interaction:
    inter = db.get(Interaction, pid)
    if not inter:
        inter = Interaction(paper_id=pid)
        db.add(inter)
    return inter


# ---------------------------------------------------------------- status / sync
@router.get("/status")
def status(db: Session = Depends(get_db)):
    total = db.execute(select(func.count()).select_from(Paper)).scalar_one()
    latest = db.execute(select(func.max(Paper.published_at))).scalar_one_or_none()
    return {
        "papers": total,
        "latest_published": latest.isoformat() if latest else None,
        "categories": settings.categories,
        "window_days": settings.sync_window_days,
        "ai_enabled": settings.ai_enabled,
        "ai_ready": settings.ai_ready,
        "llm_model": settings.llm_model,
        "sync": arxiv.status(),
    }


@router.post("/sync")
def sync(bg: BackgroundTasks):
    if arxiv.status().get("running"):
        return {"ok": True, "running": True}
    bg.add_task(arxiv.sync)
    return {"ok": True, "started": True}


# ---------------------------------------------------------------- feed
@router.get("/feed")
def feed(n: int = 6, bg: BackgroundTasks = None, db: Session = Depends(get_db)):
    picked = recommend.pick(db, n)
    now = utcnow()
    for p, _ in picked:
        db.add(Event(paper_id=p.id, kind="shown", created_at=now))
    db.commit()
    cards = [recommend.card(db, p, reason) for p, reason in picked]
    if bg is not None:
        for p, _ in picked:
            if not figures.cached(p.id):
                bg.add_task(figures.ensure, p)
    msg = ""
    if not picked:
        total = db.execute(select(func.count()).select_from(Paper)).scalar_one()
        msg = "尚未抓取论文，请点击同步" if total == 0 else "本时间窗口内的论文已刷完"
    return {"cards": cards, "message": msg}


# ---------------------------------------------------------------- events
@router.post("/events")
def add_event(e: EventIn, db: Session = Depends(get_db)):
    kind = e.kind
    if db.get(Paper, e.paper_id) is None:
        raise HTTPException(404, "paper not found")
    db.add(Event(paper_id=e.paper_id, kind=kind))
    now = utcnow()
    mapping = {
        "like": ("liked", True), "unlike": ("liked", False),
        "save": ("saved", True), "unsave": ("saved", False),
        "hide": ("hidden", True), "unhide": ("hidden", False),
    }
    if kind in mapping:
        col, val = mapping[kind]
        inter = _interaction(db, e.paper_id)
        setattr(inter, col, val)
        inter.updated_at = now
    db.commit()
    return {"ok": True}


@router.post("/seen/reset")
def reset_seen(db: Session = Depends(get_db)):
    db.execute(delete(Event).where(Event.kind == "shown"))
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- papers
@router.get("/papers/{pid:path}")
def paper_detail(pid: str, db: Session = Depends(get_db)):
    p = _paper_or_404(db, pid)
    c = recommend.card(db, p)
    c["glance"] = analyze_svc.get_analysis(db, pid, "glance")
    c["credibility"] = analyze_svc.get_analysis(db, pid, "credibility")
    return c


@router.get("/figure/{pid:path}")
def paper_figure(pid: str, db: Session = Depends(get_db)):
    p = _paper_or_404(db, pid)
    path = figures.ensure(p)
    if not path:
        raise HTTPException(404, "figure not available")
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


@router.post("/papers/{pid:path}/note")
def set_note(pid: str, body: NoteIn, db: Session = Depends(get_db)):
    _paper_or_404(db, pid)
    inter = _interaction(db, pid)
    inter.note = (body.note or "").strip() or None
    inter.updated_at = utcnow()
    db.commit()
    return {"ok": True, "note": inter.note}


# ---------------------------------------------------------------- search
def _fts_query(q: str) -> str:
    tokens = [t.replace('"', "") for t in q.split() if t.strip()]
    return " ".join(f'"{t}"*' for t in tokens)


@router.get("/search")
def search(
    q: str, limit: int = 20, offset: int = 0, online: bool = False,
    db: Session = Depends(get_db),
):
    q = (q or "").strip()
    if not q:
        return {"cards": [], "total": 0, "has_more": False, "source": "none"}
    limit = max(1, min(20, limit))
    offset = max(0, offset)

    if online:
        try:
            entries, total = arxiv.search(q, offset, limit)
            papers = arxiv.save_entries(db, entries)
            cards = [recommend.card(db, p) for p in papers]
            has_more = bool(cards) and offset + len(cards) < min(total, 2000)
            return {
                "cards": cards,
                "total": min(total, 2000),
                "has_more": has_more,
                "source": "arxiv",
            }
        except Exception as e:  # noqa: BLE001
            log.warning("online arxiv search failed: %s", e)
            # 失败时退回本地搜索
            res = _local_search(db, q, limit, offset)
            res["source"] = "local"
            res["notice"] = f"arXiv 在线搜索失败（{e}），已显示本地结果"
            return res

    return _local_search(db, q, limit, offset)


def _local_search(db: Session, q: str, limit: int, offset: int) -> dict:
    try:
        total = db.execute(
            text("SELECT count(*) FROM papers_fts WHERE papers_fts MATCH :q"),
            {"q": _fts_query(q)},
        ).scalar_one()
        ids = list(
            db.execute(
                text(
                    "SELECT paper_id FROM papers_fts WHERE papers_fts MATCH :q "
                    "ORDER BY bm25(papers_fts) LIMIT :lim OFFSET :off"
                ),
                {"q": _fts_query(q), "lim": limit, "off": offset},
            ).scalars()
        )
    except Exception:  # noqa: BLE001
        like = f"%{q}%"
        cond = (Paper.title.ilike(like)) | (Paper.abstract_clean.ilike(like))
        total = db.execute(select(func.count()).select_from(Paper).where(cond)).scalar_one()
        ids = list(
            db.execute(select(Paper.id).where(cond).limit(limit).offset(offset)).scalars()
        )
    papers = [db.get(Paper, i) for i in ids]
    cards = [recommend.card(db, p) for p in papers if p]
    return {
        "cards": cards,
        "total": total,
        "has_more": offset + len(cards) < total,
        "source": "local",
    }


# ---------------------------------------------------------------- AI
@router.post("/ai/translate")
def ai_translate(body: TranslateIn, db: Session = Depends(get_db)):
    try:
        if body.paper_id:
            p = _paper_or_404(db, body.paper_id)
            zh = translate.translate_abstract(db, p, body.lang)
            return {"text": zh, "cached": True}
        if not body.text:
            raise HTTPException(400, "需要 paper_id 或 text")
        return {"text": translate.translate_text(body.text, body.lang)}
    except llm.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"翻译失败: {e}") from e


@router.post("/ai/analyze")
def ai_analyze(body: AnalyzeIn, db: Session = Depends(get_db)):
    if body.kind not in ("glance", "credibility"):
        raise HTTPException(400, "kind 必须为 glance 或 credibility")
    p = _paper_or_404(db, body.paper_id)
    cached = analyze_svc.get_analysis(db, p.id, body.kind)
    if cached:
        return {"result": cached, "cached": True}
    try:
        result = analyze_svc.run_analyze(db, p, body.kind)
        return {"result": result, "cached": False}
    except llm.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"分析失败: {e}") from e


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


@router.post("/ai/analyze/stream")
def ai_analyze_stream(body: AnalyzeIn):
    """流式版 AI 分析（SSE）：status / delta / done / error 事件。"""
    if body.kind not in ("glance", "credibility"):
        raise HTTPException(400, "kind 必须为 glance 或 credibility")
    if not settings.ai_ready:
        raise HTTPException(503, "未配置 LLM_API_KEY 或已关闭 AI_ENABLED")

    def gen() -> Iterator[str]:
        db = SessionLocal()
        try:
            p = db.get(Paper, body.paper_id)
            if p is None:
                yield _sse({"type": "error", "text": "paper not found"})
                return
            cached = analyze_svc.get_analysis(db, p.id, body.kind)
            if cached:
                yield _sse({"type": "delta", "text": cached})
                yield _sse({"type": "done", "cached": True})
                return
            yield _sse({"type": "status", "text": "正在准备论文内容（必要时下载并解析 PDF）…"})
            try:
                messages, model, hint = analyze_svc.prepare(p, body.kind)
            except Exception as e:  # noqa: BLE001
                yield _sse({"type": "error", "text": f"解析论文失败: {e}"})
                return
            yield _sse({"type": "status", "text": hint})
            parts: list[str] = []
            for delta in llm.chat_stream(messages, model=model, temperature=0.2, max_tokens=4096):
                parts.append(delta)
                yield _sse({"type": "delta", "text": delta})
            result = "".join(parts).strip()
            if result:
                analyze_svc.save_analysis(db, p.id, body.kind, result, model)
            yield _sse({"type": "done", "cached": False})
        except llm.AIUnavailable as e:
            yield _sse({"type": "error", "text": str(e)})
        except Exception as e:  # noqa: BLE001
            yield _sse({"type": "error", "text": f"分析失败: {e}"})
        finally:
            db.close()

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------------------------------------------------------------- folders
@router.get("/folders")
def list_folders(db: Session = Depends(get_db)):
    folders = db.execute(select(Folder).order_by(Folder.name)).scalars().all()
    out = []
    for f in folders:
        cnt = db.execute(
            select(func.count()).select_from(FolderPaper).where(FolderPaper.folder_id == f.id)
        ).scalar_one()
        out.append({"id": f.id, "name": f.name, "count": cnt})
    return {"folders": out}


@router.post("/folders")
def create_folder(body: FolderIn, db: Session = Depends(get_db)):
    name = body.name.strip()
    if not name:
        raise HTTPException(400, "文件夹名不能为空")
    if db.execute(select(Folder).where(Folder.name == name)).scalar_one_or_none():
        raise HTTPException(409, "文件夹已存在")
    f = Folder(name=name)
    db.add(f)
    db.commit()
    return {"id": f.id, "name": f.name, "count": 0}


@router.delete("/folders/{fid}")
def delete_folder(fid: int, db: Session = Depends(get_db)):
    f = db.get(Folder, fid)
    if not f:
        raise HTTPException(404, "文件夹不存在")
    db.delete(f)
    db.commit()
    return {"ok": True}


@router.post("/folders/{fid}/papers")
def add_to_folder(fid: int, body: FolderPaperIn, db: Session = Depends(get_db)):
    if not db.get(Folder, fid):
        raise HTTPException(404, "文件夹不存在")
    _paper_or_404(db, body.paper_id)
    exists = db.execute(
        select(FolderPaper).where(
            FolderPaper.folder_id == fid, FolderPaper.paper_id == body.paper_id
        )
    ).scalar_one_or_none()
    if not exists:
        db.add(FolderPaper(folder_id=fid, paper_id=body.paper_id))
        db.commit()
    return {"ok": True}


@router.delete("/folders/{fid}/papers/{pid:path}")
def remove_from_folder(fid: int, pid: str, db: Session = Depends(get_db)):
    db.execute(
        delete(FolderPaper).where(
            FolderPaper.folder_id == fid, FolderPaper.paper_id == pid
        )
    )
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------- library / export
def _library_papers(db: Session, kind: str) -> list[Paper]:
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
    elif kind == "liked":
        q = (
            select(Paper).join(Interaction, Interaction.paper_id == Paper.id)
            .where(Interaction.liked.is_(True))
            .order_by(Interaction.updated_at.desc())
        )
    elif kind == "saved":
        q = (
            select(Paper).join(Interaction, Interaction.paper_id == Paper.id)
            .where(Interaction.saved.is_(True))
            .order_by(Interaction.updated_at.desc())
        )
    elif kind == "note":
        q = (
            select(Paper).join(Interaction, Interaction.paper_id == Paper.id)
            .where(Interaction.note.is_not(None), Interaction.note != "")
            .order_by(Interaction.updated_at.desc())
        )
    elif kind == "hidden":
        q = (
            select(Paper).join(Interaction, Interaction.paper_id == Paper.id)
            .where(Interaction.hidden.is_(True))
            .order_by(Interaction.updated_at.desc())
        )
    elif kind.startswith("folder:"):
        fid = int(kind.split(":", 1)[1])
        q = (
            select(Paper)
            .join(FolderPaper, FolderPaper.paper_id == Paper.id)
            .where(FolderPaper.folder_id == fid)
            .order_by(FolderPaper.created_at.desc())
        )
    else:
        q = select(Paper).limit(0)
    return list(db.execute(q).scalars().all())


@router.get("/library")
def library(kind: str = "all", db: Session = Depends(get_db)):
    papers = _library_papers(db, kind)
    return {"cards": [recommend.card(db, p) for p in papers]}


@router.get("/export")
def export(kind: str = "all", format: str = "bibtex", db: Session = Depends(get_db)):
    papers = _library_papers(db, kind)
    if format == "bibtex":
        body = "\n".join(export_svc.bibtex(p) for p in papers)
        media = "text/plain; charset=utf-8"
        filename = "paperbuddy.bib"
    elif format == "markdown":
        body = "\n\n".join(export_svc.markdown(p) for p in papers)
        media = "text/markdown; charset=utf-8"
        filename = "paperbuddy.md"
    elif format == "json":
        body = "[\n" + ",\n".join(export_svc.as_json(p) for p in papers) + "\n]"
        media = "application/json; charset=utf-8"
        filename = "paperbuddy.json"
    else:
        raise HTTPException(400, "format 必须为 bibtex / markdown / json")
    return PlainTextResponse(
        body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@router.get("/settings")
def get_settings_api():
    return {
        "categories": settings.categories,
        "window_days": settings.sync_window_days,
        "sync_times": settings.sync_time_list,
        "ai_enabled": settings.ai_enabled,
        "ai_ready": settings.ai_ready,
        "llm_base_url": settings.llm_base_url,
        "llm_model": settings.llm_model,
        "llm_model_reasoning": settings.llm_model_reasoning,
        "data_dir": str(settings.data_path),
    }
