"""解释生成与引用校验。

v0.1 用模板拼装，**每一句引用都来自本次检索结果**；
将来换成大模型生成时，``unknown_citations`` 负责拦截编造的 evidence_id，
拦不住的引用直接删掉，不允许出现在给用户看的文字里。
"""

from __future__ import annotations

import re
from typing import Mapping, Sequence

from hrd.common.schema import Claim, EvidenceUnit, Verdict
from hrd.decision.rules import DocumentDecision

VERDICT_WORD: dict[str, str] = {
    "true": "为真",
    "false": "为假",
    "insufficient": "证据不足",
}

REASON_TEXT: dict[str, str] = {
    "no_checkable_claim": "未发现可核查断言",
    "no_evidence": "未检索到相关证据",
    "all_neutral": "检索到的证据与本条无关",
    "evidence_unreviewed": "相关证据尚未人工核对",
    "only_d_support": "仅有最低等级来源支撑",
    "low_margin": "正反证据势均力敌，不足以判定",
    "probability_band": "证据强度落在判定区间内",
    "a_grade_refute": "存在多条最高等级的反驳证据",
    "grade_dominance": "反驳证据的等级明显高于支撑证据",
}

CITATION_RE = re.compile(r"\[([A-Za-z0-9_\-]+)\]")


def unknown_citations(text: str, known_ids: set[str]) -> list[str]:
    """返回文本中引用了、但不在本次结果集里的 id（即幻觉引用）。"""
    return sorted({cid for cid in CITATION_RE.findall(text) if cid not in known_ids})


def strip_unknown_citations(text: str, known_ids: set[str]) -> str:
    """把幻觉引用从文本中抹掉，保留其余文字。"""

    def _sub(match: re.Match[str]) -> str:
        return match.group(0) if match.group(1) in known_ids else ""

    return CITATION_RE.sub(_sub, text).strip()


def build_summary(
    claims: Sequence[Claim],
    decision: DocumentDecision,
    evidences: Mapping[str, EvidenceUnit],
) -> str:
    """生成 2–4 句结论解释，逐条引用证据 id。"""
    if not claims:
        return "未发现可核查断言，本次不作判定。"

    lines = [f"共拆出 {len(claims)} 条断言，整体判定为{VERDICT_WORD[decision.verdict]}。"]

    for claim in claims:
        sentence = f"「{claim.text}」判为{VERDICT_WORD[claim.claim_verdict]}"
        cited = [evidences[i] for i in claim.evidence_ids if i in evidences]
        if cited:
            first = cited[0]
            source = first.doc_title or first.doc_id
            sentence += f"，依据 [{first.evidence_id}]《{source}》：{first.span}"
        else:
            sentence += f"（{REASON_TEXT.get(claim.reason or '', '无依据')}）"
        lines.append(sentence)

    if decision.abstain_reason:
        lines.append(f"拒识理由：{REASON_TEXT.get(decision.abstain_reason, decision.abstain_reason)}。")

    return "\n".join(lines)


def verdict_words(verdict: Verdict) -> str:
    return VERDICT_WORD[verdict]
