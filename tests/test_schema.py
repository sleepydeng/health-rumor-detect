"""数据契约测试：三条硬约束（C1–C3）与两条聚合约束（C4–C5）必须由代码强制。"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from hrd.common.schema import (
    Claim,
    EvidenceUnit,
    Meta,
    VerdictResult,
    aggregate_verdict,
)

SPAN_WATER = "生活饮用水中亚硝酸盐（以 N 计）的限值为 1 mg/L。"


def make_evidence(**kw) -> EvidenceUnit:
    base = dict(
        evidence_id="e1",
        doc_id="GB 5749-2022",
        doc_title="生活饮用水卫生标准",
        issuer="国家卫生健康委员会",
        doc_type="mandatory_standard",
        grade_prior="A",
        grade="A",
        span=SPAN_WATER,
    )
    base.update(kw)
    return EvidenceUnit(**base)


def make_claim(**kw) -> Claim:
    base = dict(
        claim_id="c1",
        text="隔夜白开水亚硝酸盐超标，喝了会致癌",
        claim_verdict="false",
        confidence=0.9,
        p_false=0.9,
        reason="grade_dominance",
        evidence_ids=["e1"],
    )
    base.update(kw)
    return Claim(**base)


def make_meta() -> Meta:
    return Meta(
        engine_version="0.1.0",
        timestamp="2026-12-01T17:00:00+08:00",
        llm_provider="rule",
        llm_model="-",
        evidence_library="seed-v0",
    )


def make_result(**kw) -> VerdictResult:
    base = dict(
        request_id="r1",
        verdict="false",
        confidence=0.9,
        claims=[make_claim()],
        evidence=[make_evidence()],
        meta=make_meta(),
    )
    base.update(kw)
    return VerdictResult(**base)


# ---------------------------------------------------------------- 基本往返


def test_valid_result_roundtrip() -> None:
    r = make_result()
    again = VerdictResult.model_validate_json(r.model_dump_json())
    assert again == r
    assert again.verdict == "false"


# ---------------------------------------------------------------- C1


def test_c1_claim_without_evidence_cannot_be_false() -> None:
    with pytest.raises(ValidationError, match="C1"):
        make_claim(claim_verdict="false", evidence_ids=[])


def test_c1_claim_without_evidence_cannot_be_true() -> None:
    with pytest.raises(ValidationError, match="C1"):
        make_claim(claim_verdict="true", evidence_ids=[])


def test_c1_claim_without_evidence_is_insufficient() -> None:
    c = make_claim(claim_verdict="insufficient", evidence_ids=[], reason="no_evidence")
    assert c.claim_verdict == "insufficient"


# ---------------------------------------------------------------- C2


def test_c2_span_cannot_be_url() -> None:
    with pytest.raises(ValidationError, match="C2"):
        make_evidence(span="https://example.com/gb5749.html")


def test_c2_span_cannot_be_too_short() -> None:
    with pytest.raises(ValidationError, match="C2"):
        make_evidence(span="1 mg/L")


# ---------------------------------------------------------------- C3


def test_c3_claim_must_reference_existing_evidence() -> None:
    with pytest.raises(ValidationError, match="C3"):
        make_result(claims=[make_claim(evidence_ids=["e_missing"])])


def test_c3_duplicate_evidence_id_rejected() -> None:
    with pytest.raises(ValidationError, match="重复"):
        make_result(evidence=[make_evidence(), make_evidence()])


def test_c3_duplicate_claim_id_rejected() -> None:
    with pytest.raises(ValidationError, match="重复"):
        make_result(claims=[make_claim(), make_claim()])


# ---------------------------------------------------------------- C4


def test_c4_verdict_must_match_aggregate() -> None:
    with pytest.raises(ValidationError, match="C4"):
        make_result(verdict="insufficient", abstain_reason="low_margin")


def test_c4_no_claims_means_insufficient() -> None:
    r = make_result(
        claims=[], evidence=[], verdict="insufficient", abstain_reason="no_checkable_claim"
    )
    assert r.verdict == "insufficient"


def test_aggregate_verdict_orders_by_severity() -> None:
    false_claim = make_claim(claim_verdict="false", evidence_ids=["e1"])
    insuff = make_claim(claim_id="c2", claim_verdict="insufficient", evidence_ids=["e1"])
    true_claim = make_claim(claim_id="c3", claim_verdict="true", evidence_ids=["e1"])
    assert aggregate_verdict([insuff, true_claim]) == "insufficient"
    assert aggregate_verdict([insuff, false_claim, true_claim]) == "false"
    assert aggregate_verdict([]) == "insufficient"


# ---------------------------------------------------------------- C5


def test_c5_insufficient_requires_abstain_reason() -> None:
    with pytest.raises(ValidationError, match="C5"):
        make_result(
            verdict="insufficient",
            claims=[make_claim(claim_verdict="insufficient", reason="no_evidence")],
        )


def test_c5_non_insufficient_must_not_have_abstain_reason() -> None:
    with pytest.raises(ValidationError, match="C5"):
        make_result(abstain_reason="low_margin")


# ---------------------------------------------------------------- 其他字段校验


def test_unknown_policy_label_rejected() -> None:
    with pytest.raises(ValidationError, match="政策标签"):
        make_claim(policy_labels=["P9"])


def test_unknown_fallacy_label_rejected() -> None:
    with pytest.raises(ValidationError, match="谬误标签"):
        make_claim(fallacies=["F-9"])


def test_grade_cannot_exceed_prior() -> None:
    with pytest.raises(ValidationError, match="grade"):
        make_evidence(grade_prior="C", grade="A")


def test_confidence_out_of_range_rejected() -> None:
    with pytest.raises(ValidationError):
        make_claim(confidence=1.5)
