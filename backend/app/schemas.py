"""Pydantic 请求/响应模型。"""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PaperIn(BaseModel):
    """在线卡片携带的论文数据（用于按需落库）。"""

    id: str
    title: str
    abstract: str = ""
    abstract_clean: str | None = None
    authors: list[str] = Field(default_factory=list)
    categories: list[str] = Field(default_factory=list)
    primary_category: str | None = None
    comment: str | None = None
    url: str = ""
    pdf_url: str = ""
    published_at: datetime
    updated_at: datetime | None = None
    source: str | None = None
    venue: str | None = None


class EventIn(BaseModel):
    paper_id: str
    kind: str  # shown / skip / like / unlike / save / unsave / hide / unhide / open / ai
    paper: PaperIn | None = None


class TranslateIn(BaseModel):
    paper_id: str | None = None
    text: str | None = None
    lang: str = "zh"
    paper: PaperIn | None = None


class AnalyzeIn(BaseModel):
    paper_id: str
    kind: str = "glance"  # glance | credibility
    paper: PaperIn | None = None


class FolderIn(BaseModel):
    name: str


class FolderPaperIn(BaseModel):
    paper_id: str
    paper: PaperIn | None = None


class NoteIn(BaseModel):
    note: str
    paper: PaperIn | None = None


class LlmSettingsIn(BaseModel):
    api_key: str | None = None
    base_url: str | None = None
    model: str | None = None
    reasoning_model: str | None = None
