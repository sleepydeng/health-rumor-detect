"""决策规则测试：R0–R6 逐条覆盖，外加文档级聚合。

这张表就是设计文档 3.4.4，改规则必须同步改测试并说明原因。
"""

from __future__ import annotations

import pytest

from hrd.common.schema import EvidenceUnit, Grade, Stance
from hrd.decision.rules import (
    MAX_CONFIDENCE,
    ClaimDecision,
    decide_claim,
    decide_document,
)

SPAN = "生活饮用水中亚硝酸盐（以 N 计）的限值为 1 mg/L。"


def ev(stance: Stance, grade: Grade = "A", reviewed: bool = False, eid: str = "e1") -> EvidenceUnit:
    return EvidenceUnit(
        evidence_id=eid,
        doc_id="GB 5749-2022",
        doc_type="mandatory_standard",
        grade_prior=grade,
        grade=grade,
        span=SPAN,
        stance=stance,
        reviewed=reviewed,
    )


# ---------------------------------------------------------------- R0 / R1


def test_r0_no_evidence() -> None:
    d = decide_claim([])
    assert (d.verdict, d.reason) == ("insufficient", "no_evidence")


def test_r1_all_neutral() -> None:
    d = decide_claim([ev("neutral"), ev("neutral", eid="e2")])
    assert (d.verdict, d.reason) == ("insufficient", "all_neutral")


# ---------------------------------------------------------------- R2 严格模式


def test_r2_strict_review_blocks_unreviewed_evidence() -> None:
    d = decide_claim([ev("refute")], strict_review=True)
    assert (d.verdict, d.reason) == ("insufficient", "evidence_unreviewed")


def test_r2_passes_when_evidence_is_reviewed() -> None:
    d = decide_claim([ev("refute", reviewed=True)], strict_review=True)
    assert d.verdict == "false"


def test_r2_off_by_default() -> None:
    d = decide_claim([ev("refute")])
    assert d.verdict == "false"


# ---------------------------------------------------------------- R3


def test_r3_two_a_grade_refutes() -> None:
    d = decide_claim([ev("refute"), ev("refute", eid="e2")])
    assert (d.verdict, d.reason) == ("false", "a_grade_refute")


def test_r3_needs_two_not_one() -> None:
    d = decide_claim([ev("refute", grade="A")])
    # 单条 A 级反驳走 R5，不是 R3
    assert d.reason == "grade_dominance"


# ---------------------------------------------------------------- R4


def test_r4_only_d_grade_support_is_insufficient() -> None:
    d = decide_claim([ev("support", grade="D")])
    assert (d.verdict, d.reason) == ("insufficient", "only_d_support")


def test_r4_does_not_apply_with_stronger_support() -> None:
    d = decide_claim([ev("support", grade="B")])
    assert d.verdict == "true"


# ---------------------------------------------------------------- R5


def test_r5_stronger_refute_wins() -> None:
    d = decide_claim([ev("refute", grade="A"), ev("support", grade="B", eid="e2")])
    assert (d.verdict, d.reason) == ("false", "grade_dominance")


def test_r5_weaker_refute_does_not_win() -> None:
    d = decide_claim([ev("refute", grade="B"), ev("support", grade="A", eid="e2")])
    assert d.verdict == "insufficient"
    assert d.reason in ("low_margin", "probability_band")


def test_r5_ignores_d_grade_refute() -> None:
    """只有 D 级反驳、没有支撑证据：R5 的等级门槛拦住，不给假。"""
    d = decide_claim([ev("refute", grade="D")])
    assert (d.verdict, d.reason) == ("insufficient", "low_margin")


# ---------------------------------------------------------------- R6 概率带


def test_r6_pure_support_is_true() -> None:
    d = decide_claim([ev("support", grade="A")])
    assert (d.verdict, d.reason) == ("true", "probability_band")
    assert d.p_false == pytest.approx(0.0)


def test_r6_balanced_is_low_margin() -> None:
    d = decide_claim([ev("refute", grade="C"), ev("support", grade="C", eid="e2")])
    assert (d.verdict, d.reason) == ("insufficient", "low_margin")
    assert d.p_false == pytest.approx(0.5)


def test_r6_thresholds_are_cost_derived() -> None:
    """cost_fp=10 / cost_fn=1 时，p=0.5 落在带内，必须拒识。"""
    d = decide_claim([ev("refute", grade="C"), ev("support", grade="C", eid="e2")])
    assert d.verdict == "insufficient"


# ---------------------------------------------------------------- 置信度


def test_confidence_is_capped() -> None:
    for d in (
        decide_claim([ev("support")]),
        decide_claim([ev("refute")]),
        decide_claim([ev("refute"), ev("refute", eid="e2")]),
    ):
        assert 0.0 <= d.confidence <= MAX_CONFIDENCE


def test_confidence_symmetric_around_half() -> None:
    d = decide_claim([ev("refute", grade="C"), ev("support", grade="C", eid="e2")])
    assert d.confidence == pytest.approx(0.5)


# ---------------------------------------------------------------- 参数校验


def test_invalid_min_refute_grade_rejected() -> None:
    with pytest.raises(ValueError, match="min_refute_grade"):
        decide_claim([ev("refute")], min_refute_grade="S")


def test_non_positive_cost_rejected() -> None:
    with pytest.raises(ValueError, match="cost"):
        decide_claim([ev("refute")], cost_fp=0)


# ---------------------------------------------------------------- 文档级聚合


def _d(verdict: str, reason: str) -> ClaimDecision:
    return ClaimDecision(verdict, 0.5, 0.5, reason)  # type: ignore[arg-type]


def test_document_no_claims() -> None:
    d = decide_document([])
    assert (d.verdict, d.abstain_reason) == ("insufficient", "no_checkable_claim")


def test_document_false_dominates() -> None:
    d = decide_document([_d("true", "probability_band"), _d("false", "a_grade_refute")])
    assert d.verdict == "false"
    assert d.abstain_reason is None  # 非 insufficient 不得给拒识理由


def test_document_insufficient_gives_reason() -> None:
    d = decide_document([_d("true", "probability_band"), _d("insufficient", "low_margin")])
    assert d.verdict == "insufficient"
    assert d.abstain_reason == "low_margin"


def test_document_confidence_is_mean() -> None:
    a = ClaimDecision("true", 0.0, 0.9, "probability_band")
    b = ClaimDecision("true", 0.0, 0.7, "probability_band")
    assert decide_document([a, b]).confidence == pytest.approx(0.8)
