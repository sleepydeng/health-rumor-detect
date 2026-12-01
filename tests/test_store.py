"""证据库与检索测试。

重点不是「分数多少」，而是三件事：
1. 已知查询能否把正确的证据排进 top-k（召回是系统上限）；
2. 库内契约是否被守住（id 唯一、span 可回验）；
3. 异常输入是否快速失败。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from hrd.common.config import load_config, resolve_path
from hrd.common.schema import EvidenceUnit
from hrd.evidence.store import EvidenceStore

SPAN = "生活饮用水中亚硝酸盐（以 N 计）的限值为 1 mg/L。"


@pytest.fixture(scope="module")
def store() -> EvidenceStore:
    cfg = load_config()
    return EvidenceStore.from_jsonl(resolve_path(cfg, cfg["evidence"]["library"]))


def _unit(eid: str, span: str = SPAN) -> EvidenceUnit:
    return EvidenceUnit(
        evidence_id=eid,
        doc_id="GB 5749-2022",
        doc_type="mandatory_standard",
        grade_prior="A",
        grade="A",
        span=span,
    )


# ---------------------------------------------------------------- 加载


def test_loads_all_seed_units(store: EvidenceStore) -> None:
    assert len(store) == 26


def test_all_seed_units_are_marked_unreviewed(store: EvidenceStore) -> None:
    """seed 库全部未人工核对，这条必须一直为真，直到 T3.3 真正核对原文。"""
    assert all(not u.reviewed for u in store.all())


def test_missing_file_fails_fast(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        EvidenceStore.from_jsonl(tmp_path / "not-there.jsonl")


def test_empty_file_fails_fast(tmp_path: Path) -> None:
    p = tmp_path / "empty.jsonl"
    p.write_text("\n\n", encoding="utf-8")
    with pytest.raises(ValueError, match="未解析出"):
        EvidenceStore.from_jsonl(p)


def test_bad_line_reports_line_number(tmp_path: Path) -> None:
    p = tmp_path / "bad.jsonl"
    p.write_text('{"evidence_id": "x"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="1"):
        EvidenceStore.from_jsonl(p)


def test_duplicate_evidence_id_rejected() -> None:
    with pytest.raises(ValueError, match="重复"):
        EvidenceStore([_unit("e1"), _unit("e1")])


# ---------------------------------------------------------------- 检索质量


@pytest.mark.parametrize(
    "query,expected_id",
    [
        ("隔夜水亚硝酸盐超标致癌", "ev_piyao_001"),
        ("成年人每天食盐摄入量", "ev_dg2022_001"),
        ("抗生素能治感冒吗", "ev_cdc_abx_001"),
        ("保健食品能代替药物吗", "ev_samr_bjsp_001"),
        ("碱性食物能饿死癌细胞", "ev_cns_cancer_001"),
    ],
)
def test_known_queries_hit_expected_evidence(
    store: EvidenceStore, query: str, expected_id: str
) -> None:
    ids = [u.evidence_id for u in store.search(query, top_k=5)]
    assert expected_id in ids, f"{query!r} 的 top-5 未命中 {expected_id}，实际 {ids}"


def test_search_respects_top_k(store: EvidenceStore) -> None:
    assert len(store.search("食盐摄入量", top_k=2)) == 2


def test_search_returns_scores(store: EvidenceStore) -> None:
    hits = store.search("隔夜水致癌", top_k=3)
    assert all(h.score > 0 for h in hits)
    assert hits == sorted(hits, key=lambda u: u.score, reverse=True)


def test_empty_query_returns_nothing(store: EvidenceStore) -> None:
    assert store.search("", top_k=5) == []


def test_search_on_empty_store_returns_nothing() -> None:
    empty = EvidenceStore([])
    assert empty.search("任意查询", top_k=5) == []


def test_search_returns_copies(store: EvidenceStore) -> None:
    """检索结果必须是副本，改它不能污染证据库。"""
    hit = store.search("隔夜水致癌", top_k=1)[0]
    hit.span = "被篡改的文本"
    assert store.get(hit.evidence_id).span != "被篡改的文本"


# ---------------------------------------------------------------- span 回验（C2）


def test_verify_span_accepts_exact_quote(store: EvidenceStore) -> None:
    unit = store.get("ev_piyao_001")
    assert unit is not None
    assert store.verify_span("ev_piyao_001", unit.span)


def test_verify_span_rejects_tampering(store: EvidenceStore) -> None:
    assert not store.verify_span("ev_piyao_001", "隔夜水喝了必致癌")


def test_verify_span_rejects_unknown_id(store: EvidenceStore) -> None:
    assert not store.verify_span("ev_not_exist", SPAN)
