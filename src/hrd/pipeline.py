"""推理流水线：把检索、等级、立场、决策、解释串成一次核验。

对应设计文档 3.3 的数据流，v0.1 覆盖到 F7：
F1 用长度规则占位，F2/F4 的立场走语言层，F3 只做离散标签，F8 存证不做。

一条纪律：**本文件不判断真假**。所有判定都调用 decision/rules.py，
这里只负责"取材、组装、记录"。
"""

from __future__ import annotations

import time
import uuid
from datetime import datetime
from typing import Any, Mapping

from hrd.claims.policy_rules import policy_labels
from hrd.common.config import load_config, resolve_path
from hrd.common.schema import (
    Claim,
    EvidenceUnit,
    Meta,
    VerdictResult,
)
from hrd.decision.explain import build_summary, strip_unknown_citations, unknown_citations
from hrd.decision.rules import ClaimDecision, decide_claim, decide_document
from hrd.evidence.grader import apply_grade
from hrd.evidence.store import EvidenceStore
from hrd.llm.base import BaseLLM
from hrd.llm.factory import build_llm

#: 同一证据被多条断言引用时，保留信息量最大的那个立场
STANCE_PRIORITY: dict[str, int] = {"neutral": 0, "support": 1, "refute": 2}

#: F1 占位：短于此长度的输入不认为含可核查内容
MIN_INPUT_LEN = 6


class Engine:
    """一次构造、多次调用。构造时加载证据库与语言层，避免每次请求重读文件。"""

    def __init__(
        self,
        cfg: Mapping[str, Any] | None = None,
        store: EvidenceStore | None = None,
        llm: BaseLLM | None = None,
    ) -> None:
        self.cfg = dict(cfg) if cfg else load_config()
        self.store = store or EvidenceStore.from_jsonl(
            resolve_path(self.cfg, self.cfg["evidence"]["library"])
        )
        self.llm = llm or build_llm(self.cfg)

        self._top_k = int(self.cfg["engine"].get("top_k", 8))
        self._max_claims = int(self.cfg["engine"].get("max_claims", 5))
        self._stale_years = int(self.cfg["evidence"].get("stale_years", 5))
        self._strict = bool(self.cfg["decision"].get("strict_review", False))
        self._cost_fp = int(self.cfg["decision"].get("cost_fp", 10))
        self._cost_fn = int(self.cfg["decision"].get("cost_fn", 1))
        self._min_refute = str(self.cfg["decision"].get("min_refute_grade", "C"))
        self._library_name = str(self.cfg["evidence"]["library"])
        self._all_reviewed = all(u.reviewed for u in self.store.all())

    # ------------------------------------------------------------ 对外

    def verify(self, text: str, request_id: str | None = None) -> VerdictResult:
        started = time.perf_counter()
        warnings: list[str] = []

        raw_claims = self._decompose(text, warnings)

        claims: list[Claim] = []
        decisions: list[ClaimDecision] = []
        cited: dict[str, EvidenceUnit] = {}

        for index, claim_text in enumerate(raw_claims, start=1):
            graded = self._retrieve(claim_text)
            decision = decide_claim(
                graded,
                cost_fp=self._cost_fp,
                cost_fn=self._cost_fn,
                min_refute_grade=self._min_refute,
                strict_review=self._strict,
            )
            decisions.append(decision)

            evidence_ids: list[str] = []
            for unit in graded:
                if unit.stance == "neutral":
                    continue
                evidence_ids.append(unit.evidence_id)
                previous = cited.get(unit.evidence_id)
                if previous is None or (
                    STANCE_PRIORITY[unit.stance] > STANCE_PRIORITY[previous.stance]
                ):
                    cited[unit.evidence_id] = unit

            claims.append(
                Claim(
                    claim_id=f"c{index}",
                    text=claim_text,
                    fallacies=[],
                    policy_labels=policy_labels(claim_text),
                    claim_verdict=decision.verdict,
                    confidence=decision.confidence,
                    p_false=decision.p_false,
                    reason=decision.reason,
                    evidence_ids=evidence_ids,
                )
            )

        document = decide_document(decisions)
        summary = build_summary(claims, document, cited)

        unknown = unknown_citations(summary, set(cited))
        if unknown:
            summary = strip_unknown_citations(summary, set(cited))
            warnings.append("citation_hallucination_stripped")
        if not self._all_reviewed:
            warnings.append("evidence_unreviewed")

        meta = Meta(
            engine_version=str(self.cfg["engine"].get("version", "0.0.0")),
            timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
            llm_provider=self.llm.provider,
            llm_model=self.llm.model,
            evidence_library=self._library_name,
            evidence_reviewed=self._all_reviewed,
            strict_review=self._strict,
            latency_ms=int((time.perf_counter() - started) * 1000),
            warnings=warnings,
        )

        return VerdictResult(
            request_id=request_id or str(uuid.uuid4()),
            verdict=document.verdict,
            confidence=document.confidence,
            abstain_reason=document.abstain_reason,
            claims=claims,
            evidence=list(cited.values()),
            summary=summary,
            meta=meta,
        )

    # ------------------------------------------------------------ 内部

    def _decompose(self, text: str, warnings: list[str]) -> list[str]:
        if len(text.strip()) < MIN_INPUT_LEN:
            return []
        try:
            return self.llm.decompose(text, self._max_claims)
        except Exception as exc:  # noqa: BLE001 - 语言层失败不得让整次核验崩掉
            warnings.append(f"decompose_failed:{type(exc).__name__}")
            return []

    def _retrieve(self, claim_text: str) -> list[EvidenceUnit]:
        hits = self.store.search(claim_text, self._top_k)
        graded = [apply_grade(h, stale_years=self._stale_years) for h in hits]
        for unit in graded:
            unit.stance = self.llm.judge_stance(claim_text, unit.span)
        return graded
