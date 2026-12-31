"""PDF 下载与文本抽取（PyMuPDF）。接受 ORM Paper 或在线 dict。"""
from __future__ import annotations

import logging
from typing import Any

from ..config import settings

log = logging.getLogger("paperbuddy.pdf")

MAX_CHARS = 60_000


def _field(paper: Any, key: str, default: str = "") -> str:
    if isinstance(paper, dict):
        return paper.get(key) or default
    return getattr(paper, key, None) or default


def safe_pid(paper: Any) -> str:
    return _field(paper, "id").replace("/", "_").replace(":", "_")


def download_pdf(paper: Any) -> str:
    import httpx

    pid = _field(paper, "id")
    path = settings.pdf_dir / f"{safe_pid(paper)}.pdf"
    if path.exists() and path.stat().st_size > 1000:
        return str(path)
    pdf_url = _field(paper, "pdf_url") or f"https://arxiv.org/pdf/{pid}"
    with httpx.Client(
        timeout=90, follow_redirects=True, headers={"User-Agent": "PaperBuddy/0.1 (local use)"}
    ) as c:
        r = c.get(pdf_url)
        r.raise_for_status()
    path.write_bytes(r.content)
    return str(path)


def extract_text(paper: Any, max_chars: int = MAX_CHARS) -> str:
    import pymupdf as fitz  # PyMuPDF

    path = download_pdf(paper)
    doc = fitz.open(path)
    parts: list[str] = []
    total = 0
    try:
        for page in doc:
            t = page.get_text("text")
            parts.append(t)
            total += len(t)
            if total >= max_chars:
                break
    finally:
        doc.close()
    text = " ".join("\n".join(parts).split())
    return text[:max_chars]
