"""证据等级评定（简化 GRADE，v0.1 三条降级规则）。

规则只降不升：`grade` 永远不高于 `grade_prior`（schema 也会兜底拦一次）。

三条：
1. 文档状态为 ``superseded``（已被新版替代）→ 降一级；
2. 来源类型为媒体/商业科普 → 直接降为 D（仅作对照，不作判定依据）；
3. 研究类证据（单篇研究/系统综述）发表超过 ``stale_years`` 年 → 降一级。

没有实现的：GRADE 的偏倚风险、不一致性、间接性、不精确性、发表偏倚五维，
留给 T3.12。当前版本**不得**用于报告任何等级评定的一致性指标。
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Sequence

from hrd.common.schema import EvidenceUnit, Grade

#: 降一级映射
DOWNGRADE: dict[str, str] = {"A": "B", "B": "C", "C": "D", "D": "D"}

#: 仅作对照的来源类型：无论先验等级如何，一律 D
WEAK_SOURCE_TYPES: frozenset[str] = frozenset({"media", "commercial"})

#: 会随时间失效的研究类来源
RESEARCH_TYPES: frozenset[str] = frozenset({"research", "systematic_review"})


def parse_date(value: str | None) -> date | None:
    """解析 YYYY-MM-DD（允许带时间部分）；解析失败返回 None，不抛异常。"""
    if not value:
        return None
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def grade_of(
    unit: EvidenceUnit,
    *,
    stale_years: int = 5,
    today: date | None = None,
) -> tuple[Grade, list[str]]:
    """返回 (等级, 降级原因列表)。无降级时原因列表为空。"""
    if unit.doc_type in WEAK_SOURCE_TYPES:
        return "D", ["weak_source_type"]

    grade: str = unit.grade_prior
    reasons: list[str] = []

    if unit.status == "superseded":
        grade = DOWNGRADE[grade]
        reasons.append("superseded")

    if unit.doc_type in RESEARCH_TYPES:
        published = parse_date(unit.publish_date)
        if published is not None:
            age_days = ((today or date.today()) - published).days
            if age_days > stale_years * 365:
                grade = DOWNGRADE[grade]
                reasons.append("stale_research")

    return grade, reasons  # type: ignore[return-value]


def apply_grade(
    unit: EvidenceUnit,
    *,
    stale_years: int = 5,
    today: date | None = None,
) -> EvidenceUnit:
    """返回写入 grade 的副本，不改动入参。"""
    graded = unit.model_copy(deep=True)
    graded.grade, _ = grade_of(unit, stale_years=stale_years, today=today)
    return graded


def apply_grades(
    units: Sequence[EvidenceUnit],
    *,
    stale_years: int = 5,
    today: date | None = None,
) -> list[EvidenceUnit]:
    return [apply_grade(u, stale_years=stale_years, today=today) for u in units]
