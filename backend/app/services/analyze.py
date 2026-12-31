"""AI 解读与真实性分析。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..models import Analysis, Paper
from . import llm

GLANCE_SYS = """你是一名计算机领域的资深研究者。阅读论文摘要/正文，输出结构化中文解读，使用 Markdown：
## 一句话总结
## 解决的问题
## 思路与方法
## 结果
## 贡献
## 局限性
只依据给定内容，不编造；未提及的信息写「摘要未提供」。
数学公式使用 LaTeX：行内 $...$，独立公式 $$...$$。"""

CREDIBILITY_SYS = """你是一名严谨的实验方法学审稿人。任务：评估这篇论文的**实验数据是否可靠**。
逐项给出 1-5 分（附简短理由），最后给出总体可信度。

评估维度：
1. 数据来源与规模（数据集是否公开、样本量是否充足）
2. 基线与对照是否公平、是否使用最新强基线
3. 指标选择是否合理、是否报告方差/多次运行/显著性
4. 是否有充分的消融实验
5. 实现细节与可复现性（代码、超参、算力）
6. 结论是否被实验支持、是否存在过度外推或选择性报告
7. 可疑点 / 缺失信息清单

输出 Markdown 表格 + 结论。若论文正文中找不到某项信息，明确标注「正文未提供」。
数学公式使用 LaTeX：行内 $...$，独立公式 $$...$$。"""


def get_analysis(db: Session, paper_id: str, kind: str) -> str | None:
    row = db.execute(
        select(Analysis).where(Analysis.paper_id == paper_id, Analysis.kind == kind)
    ).scalar_one_or_none()
    return row.result if row else None


def save_analysis(db: Session, paper_id: str, kind: str, result: str, model: str) -> None:
    row = db.execute(
        select(Analysis).where(Analysis.paper_id == paper_id, Analysis.kind == kind)
    ).scalar_one_or_none()
    if row:
        row.result, row.model = result, model
    else:
        db.add(Analysis(paper_id=paper_id, kind=kind, result=result, model=model))
    db.commit()


def glance_messages(paper: Paper, full_text: str | None = None) -> list[dict]:
    content = f"标题: {paper.title}\n摘要: {paper.abstract_clean}"
    if full_text:
        content += f"\n\n正文（节选）:\n{full_text}"
    return [
        {"role": "system", "content": GLANCE_SYS},
        {"role": "user", "content": content},
    ]


def credibility_messages(paper: Paper, full_text: str) -> list[dict]:
    content = (
        f"标题: {paper.title}\n摘要: {paper.abstract_clean}\n\n"
        f"论文正文（节选，可能被截断）:\n{full_text}"
    )
    return [
        {"role": "system", "content": CREDIBILITY_SYS},
        {"role": "user", "content": content},
    ]


def model_for(kind: str) -> str:
    return settings.llm_model_reasoning if kind == "credibility" else settings.llm_model


def model_label(kind: str) -> str:
    return model_for(kind)


def prepare(paper: Paper, kind: str) -> tuple[list[dict], str, str]:
    """构造 LLM 输入。返回 (messages, model, 阶段提示)。可能触发 PDF 下载/解析。"""
    from . import pdf  # 延迟导入 PyMuPDF

    if kind == "credibility":
        full_text = pdf.extract_text(paper)
        return (
            credibility_messages(paper, full_text),
            model_for(kind),
            "已解析全文 PDF，正在评估实验数据可靠性…",
        )
    full_text = None
    try:
        full_text = pdf.extract_text(paper)
    except Exception:  # noqa: BLE001
        full_text = None
    hint = "已解析全文 PDF，正在生成解读…" if full_text else "未能获取全文，基于摘要生成解读…"
    return glance_messages(paper, full_text), model_for(kind), hint


def run_analyze(db: Session, paper: Paper, kind: str) -> str:
    cached = get_analysis(db, paper.id, kind)
    if cached:
        return cached
    from . import pdf  # 延迟导入 PyMuPDF

    from . import pdf

    if kind == "credibility":
        full_text = pdf.extract_text(paper)
        messages = credibility_messages(paper, full_text)
    else:
        full_text = None
        try:
            full_text = pdf.extract_text(paper)
        except Exception:  # noqa: BLE001
            full_text = None
        messages = glance_messages(paper, full_text)
    model = model_for(kind)
    result = llm.chat(messages, model=model, temperature=0.2, max_tokens=3000)
    save_analysis(db, paper.id, kind, result, model)
    return result
