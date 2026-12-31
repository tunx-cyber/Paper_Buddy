"""PDF 下载与文本抽取（PyMuPDF）。"""
from __future__ import annotations

import logging

import fitz  # PyMuPDF
import httpx

from ..config import settings
from ..models import Paper

log = logging.getLogger("paperbuddy.pdf")

MAX_CHARS = 60_000


def download_pdf(paper: Paper) -> str:
    path = settings.pdf_dir / f"{paper.id}.pdf"
    if path.exists() and path.stat().st_size > 1000:
        return str(path)
    with httpx.Client(timeout=90, follow_redirects=True,
                      headers={"User-Agent": "PaperBuddy/0.1 (local use)"}) as c:
        r = c.get(paper.pdf_url or f"https://arxiv.org/pdf/{paper.id}")
        r.raise_for_status()
    path.write_bytes(r.content)
    return str(path)


def extract_text(paper: Paper, max_chars: int = MAX_CHARS) -> str:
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
    text = "\n".join(parts)
    text = " ".join(text.split())
    return text[:max_chars]
