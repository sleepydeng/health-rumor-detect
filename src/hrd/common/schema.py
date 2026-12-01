"""全局数据结构：各模块共用的唯一真源（对应设计文档 T0.2）。

三条契约约束在这里**用校验器强制**，不靠注释与自觉：

- C1 断言无证据时，结论只能是 ``insufficient``；
- C2 ``evidence.span`` 必须是原文片段，不能是链接或过短摘要；
- C3 断言引用的 ``evidence_id`` 必须出现在本次响应的证据集合中。

另有两条聚合约束：

- C4 文档级结论必须等于各断言结论中「最严重」的一个（假 > 不足 > 真）；
- C5 结论为 ``insufficient`` 时必须给出 ``abstain_reason``，其余情况不得给出。
"""

from __future__ import annotations

from typing import Literal, Sequence

from pydantic import BaseModel, Field, field_validator, model_validator

Grade = Literal["A", "B", "C", "D"]
Stance = Literal["support", "refute", "neutral"]
Verdict = Literal["true", "false", "insufficient"]
DocStatus = Literal["effective", "superseded"]

Reason = Literal[
    "no_checkable_claim",
    "no_evidence",
    "all_neutral",
    "evidence_unreviewed",
    "only_d_support",
    "low_margin",
    "a_grade_refute",
    "grade_dominance",
    "probability_band",
]

#: 证据等级强弱，数字越大越强
GRADE_RANK: dict[str, int] = {"A": 4, "B": 3, "C": 2, "D": 1}

#: 结论严重度，数字越大越"重"
VERDICT_SEVERITY: dict[str, int] = {"true": 0, "insufficient": 1, "false": 2}

POLICY_LABELS: frozenset[str] = frozenset({"P1", "P2", "P3", "P4", "P5"})
FALLACY_LABELS: frozenset[str] = frozenset({f"F-{i}" for i in range(1, 7)})

#: span 最短长度：短于此长度无法自证是可引用的规范陈述（如 "1 mg/L" 这类片段不算证据）
MIN_SPAN_LEN = 8


def aggregate_verdict(claims: Sequence["Claim"]) -> Verdict:
    """文档级结论 = 各断言中最严重的结论；无断言时视为「证据不足」。"""
    if not claims:
        return "insufficient"
    return max(claims, key=lambda c: VERDICT_SEVERITY[c.claim_verdict]).claim_verdict


class Claim(BaseModel):
    claim_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    fallacies: list[str] = Field(default_factory=list)
    policy_labels: list[str] = Field(default_factory=list)
    claim_verdict: Verdict = "insufficient"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    p_false: float = Field(default=0.5, ge=0.0, le=1.0)
    reason: Reason | None = None
    evidence_ids: list[str] = Field(default_factory=list)
    rationale: str = ""

    @field_validator("fallacies")
    @classmethod
    def _known_fallacies(cls, v: list[str]) -> list[str]:
        unknown = [x for x in v if x not in FALLACY_LABELS]
        if unknown:
            raise ValueError(f"未知谬误标签 {unknown}，合法值 {sorted(FALLACY_LABELS)}")
        return v

    @field_validator("policy_labels")
    @classmethod
    def _known_policy_labels(cls, v: list[str]) -> list[str]:
        unknown = [x for x in v if x not in POLICY_LABELS]
        if unknown:
            raise ValueError(f"未知政策标签 {unknown}，合法值 {sorted(POLICY_LABELS)}")
        return v

    @model_validator(mode="after")
    def _c1_no_evidence_no_verdict(self) -> "Claim":
        if not self.evidence_ids and self.claim_verdict != "insufficient":
            raise ValueError(
                f"C1 违反：断言 {self.claim_id} 无证据，结论只能是 insufficient"
            )
        return self


class EvidenceUnit(BaseModel):
    evidence_id: str = Field(min_length=1)
    doc_id: str = Field(min_length=1)
    doc_title: str = ""
    issuer: str = ""
    doc_type: str
    publish_date: str | None = None
    effective_date: str | None = None
    clause_no: str | None = None
    section_path: str | None = None
    grade_prior: Grade
    grade: Grade = "D"
    span: str
    url: str | None = None
    reviewed: bool = False
    status: DocStatus = "effective"
    # 运行时字段：相对当前断言
    stance: Stance = "neutral"
    score: float = 0.0

    @field_validator("span")
    @classmethod
    def _c2_span_must_be_quote(cls, v: str) -> str:
        s = v.strip()
        if len(s) < MIN_SPAN_LEN:
            raise ValueError(f"C2 违反：span 过短（{len(s)} < {MIN_SPAN_LEN}），必须是原文片段")
        if s.startswith(("http://", "https://")):
            raise ValueError("C2 违反：span 不能是链接，必须是原文片段")
        return s

    @model_validator(mode="after")
    def _grade_not_stronger_than_prior(self) -> "EvidenceUnit":
        if GRADE_RANK[self.grade] > GRADE_RANK[self.grade_prior]:
            raise ValueError(
                f"证据 {self.evidence_id} 的 grade({self.grade}) 不得高于 grade_prior({self.grade_prior})"
            )
        return self


class Meta(BaseModel):
    engine_version: str
    timestamp: str
    llm_provider: str
    llm_model: str
    evidence_library: str
    evidence_reviewed: bool = False
    strict_review: bool = False
    latency_ms: int = Field(default=0, ge=0)
    warnings: list[str] = Field(default_factory=list)


class VerdictResult(BaseModel):
    request_id: str = Field(min_length=1)
    verdict: Verdict
    confidence: float = Field(ge=0.0, le=1.0)
    abstain_reason: Reason | None = None
    claims: list[Claim] = Field(default_factory=list)
    evidence: list[EvidenceUnit] = Field(default_factory=list)
    summary: str = ""
    meta: Meta

    @model_validator(mode="after")
    def _contract(self) -> "VerdictResult":
        # C3 前段：id 唯一
        eids = [e.evidence_id for e in self.evidence]
        if len(eids) != len(set(eids)):
            dup = sorted({x for x in eids if eids.count(x) > 1})
            raise ValueError(f"evidence_id 重复：{dup}")

        cids = [c.claim_id for c in self.claims]
        if len(cids) != len(set(cids)):
            dup = sorted({x for x in cids if cids.count(x) > 1})
            raise ValueError(f"claim_id 重复：{dup}")

        # C3：引用必须落在本次证据集合内
        known = set(eids)
        for c in self.claims:
            missing = [x for x in c.evidence_ids if x not in known]
            if missing:
                raise ValueError(
                    f"C3 违反：断言 {c.claim_id} 引用了本次结果中不存在的证据 {missing}"
                )

        # C4：文档级结论必须等于聚合结论
        expected = aggregate_verdict(self.claims)
        if self.verdict != expected:
            raise ValueError(
                f"C4 违反：verdict={self.verdict}，但按断言聚合应为 {expected}"
            )

        # C5：拒识理由与结论匹配
        if self.verdict == "insufficient" and self.abstain_reason is None:
            raise ValueError("C5 违反：结论为 insufficient 时必须给出 abstain_reason")
        if self.verdict != "insufficient" and self.abstain_reason is not None:
            raise ValueError("C5 违反：非 insufficient 的结论不得给出 abstain_reason")

        return self


class VerifyRequest(BaseModel):
    text: str = Field(min_length=1)
    request_id: str | None = None
