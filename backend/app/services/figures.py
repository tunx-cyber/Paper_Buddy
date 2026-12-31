"""论文配图：优先 arXiv HTML 的 Figure 1，失败则渲染 PDF 首页。结果缓存本地。"""
from __future__ import annotations

import logging
from pathlib import Path
from urllib.parse import urljoin

from ..config import settings
from ..models import Paper
from . import pdf

log = logging.getLogger("paperbuddy.figures")

EXTS = ("png", "jpg", "jpeg", "webp")
UA = {"User-Agent": "PaperBuddy/0.1 (local use)"}


def cached(pid: str) -> Path | None:
    for ext in EXTS:
        p = settings.fig_dir / f"{_safe(pid)}.{ext}"
        if p.exists() and p.stat().st_size > 0:
            return p
    return None


def _safe(pid: str) -> str:
    return pid.replace("/", "_")


def _from_html(pid: str) -> Path | None:
    """从 arXiv HTML 版本（LaTeXML）抓第一张 figure 的图。"""
    import httpx
    from bs4 import BeautifulSoup

    try:
        with httpx.Client(timeout=30, follow_redirects=True, headers=UA) as c:
            r = c.get(f"https://arxiv.org/html/{pid}")
            if r.status_code != 200:
                return None
            soup = BeautifulSoup(r.text, "html.parser")
            img = None
            for fig in soup.find_all("figure"):
                img = fig.find("img")
                if img and img.get("src"):
                    break
            if not img or not img.get("src"):
                return None
            src = urljoin(str(r.url), img["src"])
            ir = c.get(src, timeout=45)
            if ir.status_code != 200 or len(ir.content) < 500:
                return None
            ctype = ir.headers.get("content-type", "")
            if "svg" in ctype or src.lower().endswith(".svg"):
                return None  # 浏览器端不好统一处理，退回 PDF 渲染
            ext = "jpg" if "jpeg" in ctype or src.lower().endswith((".jpg", ".jpeg")) else (
                "webp" if "webp" in ctype or src.lower().endswith(".webp") else "png"
            )
            path = settings.fig_dir / f"{_safe(pid)}.{ext}"
            path.write_bytes(ir.content)
            return path
    except Exception as e:  # noqa: BLE001
        log.debug("html figure failed for %s: %s", pid, e)
        return None


def _from_pdf(paper: Paper) -> Path | None:
    import fitz

    try:
        path = pdf.download_pdf(paper)
        doc = fitz.open(path)
        try:
            page = doc[0]
            pix = page.get_pixmap(matrix=fitz.Matrix(1.4, 1.4))
            out = settings.fig_dir / f"{_safe(paper.id)}.png"
            pix.save(out)
            return out
        finally:
            doc.close()
    except Exception as e:  # noqa: BLE001
        log.warning("pdf figure failed for %s: %s", paper.id, e)
        return None


def ensure(paper: Paper) -> Path | None:
    hit = cached(paper.id)
    if hit:
        return hit
    return _from_html(paper.id) or _from_pdf(paper)
