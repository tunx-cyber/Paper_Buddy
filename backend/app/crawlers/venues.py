"""计算机领域顶会顶刊注册表：把 .env 里的 VENUES 短名映射到各数据源的标识。"""
from __future__ import annotations

# openalex: OpenAlex source id 列表（可用于期刊/会议聚合检索）
# openreview: api2.openreview.net 的 venueid 模板（{year} 替换为年份）
# acl: ACL Anthology 事件 slug 前缀（/events/{slug}-{year}/）
VENUES: dict[str, dict] = {
    "iclr": {
        "label": "ICLR",
        "openalex": ["S4306419637"],
        "openreview": "ICLR.cc/{year}/Conference",
    },
    "neurips": {
        "label": "NeurIPS",
        "openalex": ["S4363606243"],
        "openreview": "NeurIPS.cc/{year}/Conference",
    },
    "icml": {
        "label": "ICML",
        "openalex": ["S4306419644"],
        "openreview": "ICML.cc/{year}/Conference",
    },
    "cvpr": {"label": "CVPR", "openalex": ["S4210176548"]},
    "iccv": {"label": "ICCV", "openalex": []},
    "eccv": {"label": "ECCV", "openalex": []},
    "acl": {"label": "ACL", "openalex": ["S4393915740"], "acl": "acl"},
    "emnlp": {"label": "EMNLP", "openalex": ["S4363608991"], "acl": "emnlp"},
    "naacl": {"label": "NAACL", "openalex": [], "acl": "naacl"},
    "eacl": {"label": "EACL", "openalex": [], "acl": "eacl"},
    "coling": {"label": "COLING", "openalex": [], "acl": "coling"},
    "tpami": {"label": "TPAMI", "openalex": ["S199944782"]},
    "tacl": {"label": "TACL", "openalex": [], "acl": "tacl"},
    "jmlr": {"label": "JMLR", "openalex": []},
}


def get(venue_key: str) -> dict | None:
    return VENUES.get(venue_key.lower())


def label(venue_key: str) -> str:
    v = get(venue_key)
    return v["label"] if v else venue_key.upper()


def all_openalex_source_ids(venue_keys: list[str]) -> list[str]:
    ids: list[str] = []
    for key in venue_keys:
        v = get(key)
        if v:
            ids.extend(v.get("openalex") or [])
    return ids
