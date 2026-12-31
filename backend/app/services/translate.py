"""翻译服务：摘要 / 任意文本 → 中文，结果缓存。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from ..config import settings
from ..models import Paper
from ..repositories import cache as cache_repo
from . import llm

SYS = (
    "你是一名严谨的学术翻译。把用户给出的论文内容翻译成简体中文，保持专业术语准确，"
    "数学公式、模型名称、数据集名称、指标名称保留英文原文。只输出译文，不要解释。"
)


def translate_text(text: str, lang: str = "zh") -> str:
    return llm.chat(
        [{"role": "system", "content": SYS}, {"role": "user", "content": text}],
        temperature=0.2,
        max_tokens=3000,
    )


def translate_abstract(db: Session, paper: Paper, lang: str = "zh") -> str:
    cached = cache_repo.get_translation(db, paper.id, "abstract", lang)
    if cached:
        return cached
    text = translate_text(paper.abstract_clean or paper.abstract, lang)
    cache_repo.save_translation(db, paper.id, "abstract", lang, text, settings.llm_model)
    return text
