"""政策标签测试：只出标签、多标签并存、不误伤普通表述。"""

from __future__ import annotations

import pytest

from hrd.claims.policy_rules import matched_terms, policy_labels


@pytest.mark.parametrize(
    "text,expected",
    [
        ("三个月治愈糖尿病", ["P1"]),
        ("可以完全替代胰岛素", ["P1"]),
        ("100%无副作用，永不复发", ["P2"]),
        ("诺贝尔奖团队研发，院士推荐", ["P3"]),
        ("成年人每天食盐不超过5克", []),
        ("今天天气不错", []),
    ],
)
def test_policy_labels(text: str, expected: list[str]) -> None:
    assert policy_labels(text) == expected


def test_multiple_labels_coexist() -> None:
    """「包治百病」同时命中疗效宣称与绝对化用语，两轴多标签不得互斥。"""
    assert policy_labels("这款药包治百病") == ["P1", "P2"]


def test_matched_terms_reports_trigger_words() -> None:
    terms = matched_terms("某院士研发，三个月治愈糖尿病")
    assert terms["P1"] == ["治愈"]
    assert terms["P3"] == ["院士"]


def test_matched_terms_empty_when_clean() -> None:
    assert matched_terms("多吃蔬菜水果") == {}
