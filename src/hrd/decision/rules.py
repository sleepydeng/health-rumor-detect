"""决策层：断言级规则 R0–R6 与文档级聚合（设计文档 3.4.4）。

两个数字决定了这套规则的性格：
- ``cost_fp=10``：把真科普判成谣言，代价是漏判的十倍；
- 由此推出的三值带 ``t_false = 10/11``、``t_true = 1/11``：
  只有证据一边倒时才给「真/假」，其余一律落到「证据不足」。

**已知偏保守行为**：R5 在完全没有支撑证据时，只要有一条 ≥C 级的反驳即可判假。
这是 v0.1 的取舍，需在 T5.2 引入「最少反驳条数」后重新标定，不要直接写进报告。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from hrd.common.schema import (
    GRADE_RANK,
    VERDICT_SEVERITY,
    EvidenceUnit,
    Reason,
    Verdict,
)

#: 规则判决时的占位概率：不是校准过的置信度，只用于展示与排序
RULE_P_FALSE = 0.9
#: 置信度上限：v0.1 未做温度校准，不允许出现 1.0 这种"绝对确定"
MAX_CONFIDENCE = 0.95


@dataclass(frozen=True)
class ClaimDecision:
    verdict: Verdict
    p_false: float
    confidence: float
    reason: Reason


@dataclass(frozen=True)
class DocumentDecision:
    verdict: Verdict
    confidence: float
    abstain_reason: Reason | None


def _confidence(p_false: float) -> float:
    return round(min(max(p_false, 1.0 - p_false), MAX_CONFIDENCE), 4)


def _decide(verdict: Verdict, p_false: float, reason: Reason) -> ClaimDecision:
    return ClaimDecision(verdict, p_false, _confidence(p_false), reason)


def decide_claim(
    evidences: Sequence[EvidenceUnit],
    *,
    cost_fp: int = 10,
    cost_fn: int = 1,
    min_refute_grade: str = "C",
    strict_review: bool = False,
) -> ClaimDecision:
    """对单条断言给出三值判定。

    ``evidences`` 必须已带上相对该断言的 ``stance``；``grade`` 必须已由 grader 填好。
    """
    if min_refute_grade not in GRADE_RANK:
        raise ValueError(f"min_refute_grade={min_refute_grade!r} 不是合法等级")
    if cost_fp <= 0 or cost_fn <= 0:
        raise ValueError("cost_fp / cost_fn 必须为正数")

    refutes = [e for e in evidences if e.stance == "refute"]
    supports = [e for e in evidences if e.stance == "support"]

    # R0 无证据
    if not evidences:
        return _decide("insufficient", 0.5, "no_evidence")

    # R1 全部无关
    if not refutes and not supports:
        return _decide("insufficient", 0.5, "all_neutral")

    # R2 严格模式：相关证据均未人工核对
    if strict_review and not any(e.reviewed for e in refutes + supports):
        return _decide("insufficient", 0.5, "evidence_unreviewed")

    # R3 A 级反驳 ≥ 2 条
    if sum(1 for e in refutes if e.grade == "A") >= 2:
        return _decide("false", RULE_P_FALSE, "a_grade_refute")

    # R4 仅有 D 级支撑、且无反驳
    if supports and not refutes and all(e.grade == "D" for e in supports):
        return _decide("insufficient", 0.5, "only_d_support")

    # R5 反驳等级 ≥ 支撑等级 + 1，且反驳本身够强
    if refutes:
        max_refute = max(GRADE_RANK[e.grade] for e in refutes)
        max_support = max((GRADE_RANK[e.grade] for e in supports), default=0)
        if max_refute >= GRADE_RANK[min_refute_grade] and max_refute >= max_support + 1:
            return _decide("false", RULE_P_FALSE, "grade_dominance")

    # R6 概率带
    if not supports:
        # 有反驳但都不足以触发 R5（例如只有 D 级反驳）：不判假
        return _decide("insufficient", 0.5, "low_margin")

    strength_refute = sum(GRADE_RANK[e.grade] for e in refutes)
    strength_support = sum(GRADE_RANK[e.grade] for e in supports)
    p_false = strength_refute / (strength_refute + strength_support)

    t_false = cost_fp / (cost_fp + cost_fn)
    t_true = cost_fn / (cost_fp + cost_fn)

    if p_false >= t_false:
        return _decide("false", p_false, "probability_band")
    if p_false <= t_true:
        return _decide("true", p_false, "probability_band")
    return _decide("insufficient", p_false, "low_margin")


def decide_document(decisions: Sequence[ClaimDecision]) -> DocumentDecision:
    """文档级结论 = 各断言中最严重的一个；置信度取均值。"""
    if not decisions:
        return DocumentDecision("insufficient", 0.0, "no_checkable_claim")

    verdict = max(decisions, key=lambda d: VERDICT_SEVERITY[d.verdict]).verdict
    confidence = round(sum(d.confidence for d in decisions) / len(decisions), 4)

    abstain: Reason | None = None
    if verdict == "insufficient":
        abstain = next(d.reason for d in decisions if d.verdict == "insufficient")

    return DocumentDecision(verdict, confidence, abstain)
