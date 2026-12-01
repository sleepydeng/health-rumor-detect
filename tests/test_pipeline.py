"""端到端流水线测试：M0 的验收用例。

判定表就是"当前系统能做到什么"的诚实记录：
规则占位 + 26 条未核对证据下，只有 4 条能判假、1 条判真，2 条只能拒识。
这不是缺陷，是这一版该有的样子。
"""

from __future__ import annotations

import pytest

from hrd.common.config import load_config
from hrd.pipeline import Engine

#: (输入, 期望文档级结论)
CASES: list[tuple[str, str]] = [
    ("隔夜白开水亚硝酸盐超标，喝了会致癌，千万不要再喝。", "false"),
    ("吃碱性食物能改变体质，饿死癌细胞，很多癌症患者就是这样治好的。", "false"),
    ("某院士研发的降糖胶囊，三个月治愈糖尿病，可以完全替代胰岛素。", "insufficient"),
    ("成年人每天食盐摄入量不要超过5克。", "true"),
    ("量子能量手环可以调理身体、增强免疫力，戴上就有感觉。", "insufficient"),
    ("感冒了吃点头孢好得快，抗生素能抗病毒。", "false"),
]


@pytest.fixture(scope="module")
def engine() -> Engine:
    return Engine()


@pytest.mark.parametrize("text,expected", CASES)
def test_demo_cases(engine: Engine, text: str, expected: str) -> None:
    assert engine.verify(text).verdict == expected


def test_supplement_case_gets_policy_labels_not_verdict(engine: Engine) -> None:
    """「院士 + 治愈 + 替代胰岛素」：政策轴命中，科学轴因无证据而拒识。

    两轴分离的意义就在这里——不因为有违规宣称就顺手判假。
    """
    result = engine.verify("某院士研发的降糖胶囊，三个月治愈糖尿病，可以完全替代胰岛素。")
    labels = set().union(*(set(c.policy_labels) for c in result.claims))
    assert {"P1", "P3"} <= labels
    assert result.verdict == "insufficient"
    assert result.abstain_reason == "all_neutral"


def test_short_input_has_no_claim(engine: Engine) -> None:
    result = engine.verify("短")
    assert result.claims == []
    assert result.verdict == "insufficient"
    assert result.abstain_reason == "no_checkable_claim"


def test_evidence_spans_are_verbatim(engine: Engine) -> None:
    """契约 C2 的运行期验证：输出的 span 必须能在证据库里原样找到。"""
    result = engine.verify("隔夜白开水亚硝酸盐超标，喝了会致癌。")
    assert result.evidence
    for unit in result.evidence:
        assert engine.store.verify_span(unit.evidence_id, unit.span)


def test_cited_ids_belong_to_result(engine: Engine) -> None:
    result = engine.verify("感冒了吃点头孢好得快，抗生素能抗病毒。")
    known = {u.evidence_id for u in result.evidence}
    for claim in result.claims:
        assert set(claim.evidence_ids) <= known


def test_abstained_claim_cites_no_evidence(engine: Engine) -> None:
    result = engine.verify("量子能量手环可以调理身体。")
    claim = result.claims[0]
    assert claim.claim_verdict == "insufficient"
    assert claim.evidence_ids == []


def test_meta_reports_unreviewed_library(engine: Engine) -> None:
    result = engine.verify("成年人每天食盐摄入量不要超过5克。")
    assert result.meta.engine_version == "0.1.0"
    assert result.meta.llm_provider == "rule"
    assert result.meta.evidence_reviewed is False
    assert "evidence_unreviewed" in result.meta.warnings
    assert result.meta.latency_ms >= 0


def test_request_id_passthrough(engine: Engine) -> None:
    result = engine.verify("成年人每天食盐摄入量不要超过5克。", request_id="req-123")
    assert result.request_id == "req-123"


def test_strict_review_blocks_unreviewed_evidence(engine: Engine) -> None:
    cfg = load_config()
    cfg["decision"]["strict_review"] = True
    strict = Engine(cfg, store=engine.store, llm=engine.llm)

    result = strict.verify("隔夜白开水亚硝酸盐超标，喝了会致癌。")
    assert result.verdict == "insufficient"
    assert result.abstain_reason == "evidence_unreviewed"
    assert result.meta.strict_review is True


def test_result_roundtrips_through_schema(engine: Engine) -> None:
    result = engine.verify("成年人每天食盐摄入量不要超过5克。")
    rebuilt = type(result).model_validate_json(result.model_dump_json())
    assert rebuilt == result
