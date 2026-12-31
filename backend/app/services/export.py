"""导出：BibTeX / Markdown / JSON。"""
from __future__ import annotations

import json

from ..models import Paper


def bibtex(paper: Paper) -> str:
    first = (paper.authors or ["unknown"])[0].split()[-1] if paper.authors else "unknown"
    year = paper.published_at.year
    key = f"{first}{year}_{paper.id.replace('.', '_').replace('/', '_')}"
    authors = " and ".join(paper.authors or [])
    return (
        f"@misc{{{key},\n"
        f"  title = {{{paper.title}}},\n"
        f"  author = {{{authors}}},\n"
        f"  year = {{{year}}},\n"
        f"  eprint = {{{paper.id}}},\n"
        f"  archivePrefix = {{arXiv}},\n"
        f"  url = {{{paper.url}}}\n"
        f"}}\n"
    )


def markdown(paper: Paper) -> str:
    return (
        f"## {paper.title}\n\n"
        f"- 作者: {', '.join(paper.authors or [])}\n"
        f"- 发布: {paper.published_at.date().isoformat()}\n"
        f"- 分类: {', '.join(paper.categories or [])}\n"
        f"- 链接: {paper.url}\n\n"
        f"{paper.abstract_clean}\n"
    )


def as_json(paper: Paper) -> str:
    return json.dumps(
        {
            "id": paper.id,
            "title": paper.title,
            "abstract": paper.abstract_clean,
            "authors": paper.authors,
            "categories": paper.categories,
            "published_at": paper.published_at.isoformat(),
            "url": paper.url,
            "pdf_url": paper.pdf_url,
        },
        ensure_ascii=False,
        indent=2,
    )
