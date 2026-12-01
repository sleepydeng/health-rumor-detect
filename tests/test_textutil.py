"""文本工具测试：别名归一、分词、字面覆盖率。"""

from __future__ import annotations

import pytest

from hrd.common.textutil import (
    ALIASES,
    char_coverage,
    normalize_aliases,
    tokens,
)


def test_alias_maps_synonyms() -> None:
    assert normalize_aliases("癌细胞") == "癌症"
    assert normalize_aliases("恶性肿瘤") == "癌症"
    assert normalize_aliases("根治糖尿病") == "治愈糖尿病"
    assert normalize_aliases("吃点消炎药") == "吃点抗生素"


def test_alias_does_not_corrupt_compound_words() -> None:
    """回归测试：不能因为存在「盐」这类短词就把「亚硝酸盐」改写坏。"""
    assert normalize_aliases("亚硝酸盐") == "亚硝酸盐"
    assert normalize_aliases("生活饮用水中亚硝酸盐限值") == "生活饮用水中亚硝酸盐限值"


def test_alias_longest_match_wins() -> None:
    # 「恶性肿瘤」必须先于「肿瘤」被匹配，否则会被切成「恶性癌症」
    assert normalize_aliases("恶性肿瘤") == "癌症"


def test_alias_table_has_no_corrupting_short_keys() -> None:
    for key in ALIASES:
        assert len(key) >= 2, f"过短的同义键 {key!r} 容易嵌套误伤"


def test_tokens_drops_stopwords_and_punctuation() -> None:
    ts = tokens("成年人，每天食盐摄入量不超过5克。")
    assert "食盐" in ts
    assert "的" not in ts
    assert "，" not in ts


def test_tokens_keeps_ascii_lowercase() -> None:
    assert "mg" in tokens("限值为 1 MG/L")


def test_char_coverage_identical_is_one() -> None:
    assert char_coverage("隔夜水致癌", "隔夜水致癌") == pytest.approx(1.0)


def test_char_coverage_unrelated_is_low() -> None:
    assert char_coverage("量子能量手环", "生活饮用水中亚硝酸盐的限值为 1 mg/L") < 0.2


def test_char_coverage_empty_query() -> None:
    assert char_coverage("", "任意文本") == 0.0
