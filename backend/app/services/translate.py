"""翻译：摘要 / 任意文本 → 中文，结果缓存。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Paper, Translation
from . import llm

SYS = (
    "你是一名严谨的学术翻译。把用户给出的论文内容翻译成简体中文，保持专业术语准确，"
    "数学公式、模型名称、数据集名称、指标名称保留英文原文。只输出译文，不要解释。"
)


def translate_text(text: str, lang: str = "zh") -> str:
    out = llm.chat(
        [{"role": "system", "content": SYS}, {"role": "user", "content": text}],
        temperature=0.2,
        max_tokens=3000,
    )
    return out


def translate_abstract(db: Session, paper: Paper, lang: str = "zh") -> str:
    row = db.execute(
        select(Translation).where(
            Translation.paper_id == paper.id,
            Translation.field == "abstract",
            Translation.target_lang == lang,
        )
    ).scalar_one_or_none()
    if row:
        return row.text
    text = translate_text(paper.abstract_clean or paper.abstract, lang)
    db.add(Translation(paper_id=paper.id, field="abstract", target_lang=lang,
                       text=text, model=llm_model_name()))
    db.commit()
    return text


def llm_model_name() -> str:
    from ..config import settings

    return settings.llm_model
