"""AI 分析服务：结构化解读（glance）与实验可靠性评估（credibility），支持缓存与流式输出。"""
from __future__ import annotations

from typing import Iterator

from sqlalchemy.orm import Session

from ..config import settings
from ..db import SessionLocal
from ..models import Paper
from ..repositories import cache as cache_repo
from ..repositories import papers as papers_repo
from . import llm

KINDS = ("glance", "credibility")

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


def model_for(kind: str) -> str:
    return settings.llm_model_reasoning if kind == "credibility" else settings.llm_model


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


def prepare(paper: Paper, kind: str) -> tuple[list[dict], str, str]:
    """构造 LLM 输入（必要时下载/解析 PDF）。返回 (messages, model, 阶段提示)。"""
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
    """非流式分析（命中缓存直接返回）。"""
    cached = cache_repo.get_analysis(db, paper.id, kind)
    if cached:
        return cached
    messages, model, _ = prepare(paper, kind)
    result = llm.chat(messages, model=model, temperature=0.2, max_tokens=3000)
    cache_repo.save_analysis(db, paper.id, kind, result, model)
    return result


def stream_analyze(paper_id: str, kind: str) -> Iterator[dict]:
    """流式分析，产出事件 dict：status / delta / done / error。结果自动写入缓存。"""
    db = SessionLocal()
    try:
        paper = papers_repo.get(db, paper_id)
        if paper is None:
            yield {"type": "error", "text": "paper not found"}
            return
        cached = cache_repo.get_analysis(db, paper_id, kind)
        if cached:
            yield {"type": "delta", "text": cached}
            yield {"type": "done", "cached": True}
            return
        yield {"type": "status", "text": "正在准备论文内容（必要时下载并解析 PDF）…"}
        try:
            messages, model, hint = prepare(paper, kind)
        except Exception as e:  # noqa: BLE001
            yield {"type": "error", "text": f"解析论文失败: {e}"}
            return
        yield {"type": "status", "text": hint}
        parts: list[str] = []
        max_tokens = 8000 if kind == "credibility" else 4096
        thinking_chars = 0
        for etype, text in llm.chat_stream_events(
            messages, model=model, temperature=0.2, max_tokens=max_tokens
        ):
            if etype == "reasoning":
                thinking_chars += len(text)
                if thinking_chars % 400 < len(text):  # 稀疏上报思考进度
                    yield {"type": "status", "text": f"模型思考中…（已输出 {thinking_chars} 字）"}
                continue
            parts.append(text)
            yield {"type": "delta", "text": text}
        result = "".join(parts).strip()
        if result:
            cache_repo.save_analysis(db, paper_id, kind, result, model)
        yield {"type": "done", "cached": False}
    except llm.AIUnavailable as e:
        yield {"type": "error", "text": str(e)}
    except Exception as e:  # noqa: BLE001
        yield {"type": "error", "text": f"分析失败: {e}"}
    finally:
        db.close()
