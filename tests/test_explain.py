"""解释生成与引用校验测试。

引用校验存在的理由：将来解释由大模型生成时，它可能编造 evidence_id。
拦不住就等于回到了「无依据的结论」。
"""

from __future__ import annotations

from hrd.common.schema import Claim, EvidenceUnit
from hrd.decision.explain import (
    build_summary,
    strip_unknown_citations,
    unknown_citations,
)
from hrd.decision.rules import DocumentDecision


def _claim(cid: str = "c1", verdict: str = "false", ids: list[str] | None = None) -> Claim:
    return Claim(
        claim_id=cid,
        text="隔夜水致癌",
        claim_verdict=verdict,  # type: ignore[arg-type]
        confidence=0.9,
        p_false=0.9,
        reason="grade_dominance",
        evidence_ids=ids if ids is not None else ["ev_a"],
    )


def _unit(eid: str = "ev_a") -> EvidenceUnit:
    return EvidenceUnit(
        evidence_id=eid,
        doc_id="联辟谣-001",
        doc_title="辟谣平台结论",
        doc_type="debunk",
        grade_prior="B",
        grade="B",
        span="隔夜菜和隔夜水中亚硝酸盐含量远低于危害剂量。",
        stance="refute",
    )


def test_unknown_citations_detected() -> None:
    assert unknown_citations("依据 [ev_a] 与 [ev_fake]", {"ev_a"}) == ["ev_fake"]


def test_unknown_citations_none_when_clean() -> None:
    assert unknown_citations("依据 [ev_a]", {"ev_a"}) == []


def test_strip_removes_only_unknown() -> None:
    cleaned = strip_unknown_citations("依据 [ev_a] 与 [ev_fake] 的结论", {"ev_a"})
    assert "[ev_a]" in cleaned
    assert "ev_fake" not in cleaned


def test_summary_without_claims() -> None:
    decision = DocumentDecision("insufficient", 0.0, "no_checkable_claim")
    assert "未发现可核查断言" in build_summary([], decision, {})


def test_summary_cites_evidence_id() -> None:
    decision = DocumentDecision("false", 0.9, None)
    summary = build_summary([_claim()], decision, {"ev_a": _unit()})
    assert "为假" in summary
    assert "[ev_a]" in summary
    assert unknown_citations(summary, {"ev_a"}) == []


def test_summary_mentions_abstain_reason() -> None:
    decision = DocumentDecision("insufficient", 0.5, "low_margin")
    claim = _claim(verdict="insufficient", ids=[])
    summary = build_summary([claim], decision, {})
    assert "拒识理由" in summary
    assert "势均力敌" in summary
