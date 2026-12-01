"""检索层：加载证据库、BM25 索引、按断言检索候选证据。

v0.1 只做稀疏检索一路（设计文档 3.4.3）。稠密向量与元数据过滤在 T3.6–T3.7 补齐。

选 BM25Plus 而非 BM25Okapi：Okapi 在词出现在多数文档时 IDF 为负，
会让排序出现「越相关分越低」的假象，v0.1 证据库只有几十条，这种情况很常见。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from rank_bm25 import BM25Plus

from hrd.common import textutil
from hrd.common.schema import EvidenceUnit


class EvidenceStore:
    """只读证据库。构造后不可变，检索返回的是副本。"""

    def __init__(self, units: Iterable[EvidenceUnit]) -> None:
        self._units: list[EvidenceUnit] = list(units)
        ids = [u.evidence_id for u in self._units]
        dup = sorted({x for x in ids if ids.count(x) > 1})
        if dup:
            raise ValueError(f"证据库存在重复 evidence_id：{dup}")

        self._by_id: dict[str, EvidenceUnit] = {u.evidence_id: u for u in self._units}

        corpus = [
            textutil.tokens(f"{u.doc_title} {u.clause_no or ''} {u.span}")
            for u in self._units
        ]
        self._bm25: BM25Plus | None = BM25Plus(corpus) if corpus else None

    # ------------------------------------------------------------ 构造

    @classmethod
    def from_jsonl(cls, path: str | Path) -> "EvidenceStore":
        p = Path(path)
        units: list[EvidenceUnit] = []
        with p.open(encoding="utf-8") as f:
            for lineno, line in enumerate(f, start=1):
                line = line.strip()
                if not line:
                    continue
                try:
                    units.append(EvidenceUnit.model_validate_json(line))
                except Exception as exc:  # noqa: BLE001 - 需要带行号报错
                    raise ValueError(f"{p}:{lineno} 证据条目不合法：{exc}") from exc
        if not units:
            raise ValueError(f"{p} 未解析出任何证据条目")
        return cls(units)

    # ------------------------------------------------------------ 查询

    def __len__(self) -> int:
        return len(self._units)

    def __contains__(self, evidence_id: object) -> bool:
        return evidence_id in self._by_id

    def all(self) -> tuple[EvidenceUnit, ...]:
        return tuple(self._units)

    def get(self, evidence_id: str) -> EvidenceUnit | None:
        return self._by_id.get(evidence_id)

    def search(self, query: str, top_k: int = 8) -> list[EvidenceUnit]:
        """返回 top_k 候选证据（按 BM25 分数降序），每条带 score。"""
        if not self._units or self._bm25 is None or top_k <= 0:
            return []
        q = textutil.tokens(query)
        if not q:
            return []
        scores = self._bm25.get_scores(q)
        ranked = sorted(range(len(self._units)), key=lambda i: scores[i], reverse=True)
        out: list[EvidenceUnit] = []
        for i in ranked[:top_k]:
            unit = self._units[i].model_copy(deep=True)
            unit.score = float(scores[i])
            out.append(unit)
        return out

    # ------------------------------------------------------------ 契约支持

    def verify_span(self, evidence_id: str, span: str) -> bool:
        """校验某条证据的 span 确实是库内原文（契约 C2 的运行期实现）。"""
        unit = self._by_id.get(evidence_id)
        return unit is not None and unit.span == span
