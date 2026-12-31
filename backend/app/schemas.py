"""Pydantic 请求/响应模型。"""
from __future__ import annotations

from pydantic import BaseModel


class EventIn(BaseModel):
    paper_id: str
    kind: str  # shown / skip / like / unlink / save / unsave / hide / unhide / open / ai


class TranslateIn(BaseModel):
    paper_id: str | None = None
    text: str | None = None
    lang: str = "zh"


class AnalyzeIn(BaseModel):
    paper_id: str
    kind: str = "glance"  # glance | credibility


class FolderIn(BaseModel):
    name: str


class FolderPaperIn(BaseModel):
    paper_id: str


class NoteIn(BaseModel):
    note: str
