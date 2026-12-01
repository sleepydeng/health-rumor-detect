"""证据等级评定测试：三条降级规则只降不升。"""

from __future__ import annotations

from datetime import date

import pytest

from hrd.common.schema import EvidenceUnit, Grade
from hrd.evidence.grader import DOWNGRADE, apply_grade, grade_of, parse_date

TODAY = date(2026, 12, 1)
SPAN = "生活饮用水中亚硝酸盐（以 N 计）的限值为 1 mg/L。"


def _unit(**kw) -> EvidenceUnit:
    base = dict(
        evidence_id="e1",
        doc_id="GB 5749-2022",
        doc_type="mandatory_standard",
        grade_prior="A",
        grade="A",
        span=SPAN,
        publish_date="2022-03-15",
    )
    base.update(kw)
    return EvidenceUnit(**base)


def test_standard_stays_at_prior() -> None:
    grade, reasons = grade_of(_unit(), today=TODAY)
    assert grade == "A"
    assert reasons == []


def test_superseded_downgrades_one_level() -> None:
    grade, reasons = grade_of(_unit(status="superseded"), today=TODAY)
    assert grade == "B"
    assert "superseded" in reasons


def test_superseded_never_goes_below_d() -> None:
    grade, _ = grade_of(_unit(grade_prior="D", grade="D", status="superseded"), today=TODAY)
    assert grade == "D"


@pytest.mark.parametrize("doc_type", ["media", "commercial"])
def test_weak_source_is_forced_to_d(doc_type: str) -> None:
    grade, reasons = grade_of(_unit(grade_prior="A", doc_type=doc_type), today=TODAY)
    assert grade == "D"
    assert reasons == ["weak_source_type"]


def test_old_research_is_downgraded() -> None:
    unit = _unit(doc_type="research", grade_prior="B", grade="B", publish_date="2015-01-01")
    grade, reasons = grade_of(unit, stale_years=5, today=TODAY)
    assert grade == "C"
    assert "stale_research" in reasons


def test_recent_research_is_kept() -> None:
    unit = _unit(doc_type="research", grade_prior="B", grade="B", publish_date="2025-06-01")
    grade, reasons = grade_of(unit, stale_years=5, today=TODAY)
    assert grade == "B"
    assert reasons == []


def test_stale_rule_does_not_apply_to_standards() -> None:
    """GB 28050-2011 至今仍然有效，不能因为"老"就降级。"""
    unit = _unit(doc_id="GB 28050-2011", publish_date="2011-10-12")
    grade, _ = grade_of(unit, stale_years=5, today=TODAY)
    assert grade == "A"


def test_malformed_date_is_ignored() -> None:
    unit = _unit(doc_type="research", grade_prior="B", grade="B", publish_date="2020年")
    grade, reasons = grade_of(unit, stale_years=5, today=TODAY)
    assert grade == "B"
    assert reasons == []


def test_apply_grade_returns_copy() -> None:
    unit = _unit(status="superseded")
    graded = apply_grade(unit, today=TODAY)
    assert graded.grade == "B"
    assert unit.grade == "A"  # 原对象不变
    assert graded is not unit


def test_grade_never_exceeds_prior() -> None:
    for prior in ("A", "B", "C", "D"):
        u = _unit(grade_prior=prior, grade=prior)
        grade, _ = grade_of(u, today=TODAY)
        assert DOWNGRADE.get(grade, "D") in ("A", "B", "C", "D")
        assert ["D", "C", "B", "A"].index(grade) >= ["D", "C", "B", "A"].index(prior)


def test_parse_date_variants() -> None:
    assert parse_date("2022-03-15") == date(2022, 3, 15)
    assert parse_date("2022-03-15T10:00:00") == date(2022, 3, 15)
    assert parse_date(None) is None
    assert parse_date("not-a-date") is None


def test_returned_grade_is_valid_literal() -> None:
    grade: Grade = grade_of(_unit(), today=TODAY)[0]
    assert grade in ("A", "B", "C", "D")
