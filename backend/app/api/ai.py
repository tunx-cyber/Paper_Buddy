"""AI 接口：翻译、分析（非流式 / SSE 流式）。

对在线卡片调用 AI 时，请求需附带 paper 数据；服务端会把该论文写入本地库后缓存结果。
"""
from __future__ import annotations

import json
import queue
import threading
from typing import Iterator

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from ..config import settings
from ..db import get_db
from ..repositories import cache as cache_repo
from ..schemas import AnalyzeIn, TranslateIn
from ..services import analyze as analyze_service
from ..services import library as library_service
from ..services import llm
from ..services import translate as translate_service

router = APIRouter(prefix="/ai", tags=["ai"])


def _ensure(db: Session, paper_id: str, payload):
    try:
        return library_service.ensure_from_payload(db, paper_id, payload)
    except library_service.PaperNotStored as ex:
        raise HTTPException(400, str(ex)) from ex


@router.post("/translate")
def ai_translate(body: TranslateIn, db: Session = Depends(get_db)):
    try:
        if body.paper_id:
            paper = _ensure(db, body.paper_id, body.paper)
            return {
                "text": translate_service.translate_abstract(db, paper, body.lang),
                "cached": True,
            }
        if not body.text:
            raise HTTPException(400, "需要 paper_id 或 text")
        return {"text": translate_service.translate_text(body.text, body.lang)}
    except llm.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except HTTPException:
        raise
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"翻译失败: {e}") from e


@router.post("/analyze")
def ai_analyze(body: AnalyzeIn, db: Session = Depends(get_db)):
    if body.kind not in analyze_service.KINDS:
        raise HTTPException(400, "kind 必须为 glance 或 credibility")
    paper = _ensure(db, body.paper_id, body.paper)
    cached = cache_repo.get_analysis(db, paper.id, body.kind)
    if cached:
        return {"result": cached, "cached": True}
    try:
        return {"result": analyze_service.run_analyze(db, paper, body.kind), "cached": False}
    except llm.AIUnavailable as e:
        raise HTTPException(503, str(e)) from e
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"分析失败: {e}") from e


def _sse(obj: dict) -> str:
    return f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"


@router.post("/analyze/stream")
def ai_analyze_stream(body: AnalyzeIn, db: Session = Depends(get_db)):
    """流式分析（SSE）：status / delta / done / error。"""
    if body.kind not in analyze_service.KINDS:
        raise HTTPException(400, "kind 必须为 glance 或 credibility")
    if not settings.ai_ready:
        raise HTTPException(503, "未配置 LLM_API_KEY 或已关闭 AI_ENABLED")
    # 先确保论文已入库（同步执行，避免流开始后才发现缺数据）
    paper = _ensure(db, body.paper_id, body.paper)

    def gen() -> Iterator[str]:
        # 生成放后台线程：等待首个 token / 解析 PDF 期间定时发 SSE 注释保活
        q: queue.Queue = queue.Queue()

        def worker() -> None:
            try:
                for event in analyze_service.stream_analyze(paper.id, body.kind):
                    q.put(event)
            except Exception as e:  # noqa: BLE001
                q.put({"type": "error", "text": f"分析失败: {e}"})
            finally:
                q.put(None)

        threading.Thread(target=worker, daemon=True, name="ai-stream").start()
        while True:
            try:
                event = q.get(timeout=3)
            except queue.Empty:
                yield ": keepalive\n\n"
                continue
            if event is None:
                break
            yield _sse(event)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
