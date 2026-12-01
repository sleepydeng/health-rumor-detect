"""规则占位的"语言层"。

存在意义：在没有模型、没有密钥、没有网络的机器上，也能把整条链路跑通并写测试。
**它的输出不能用于任何指标**（设计文档 3.6）：拆解是标点切分，立场是词面标记匹配。
"""

from __future__ import annotations

import re

from hrd.common.schema import Stance
from hrd.common.textutil import char_coverage, content_tokens
from hrd.llm.base import BaseLLM

#: 逐句切分
_SENTENCE_SPLIT = re.compile(r"[。！？!?；;\n]+")
#: 句内再按逗号切，但只在长句上做，避免把一句完整断言切碎
_CLAUSE_SPLIT = re.compile(r"[，,]")

#: 祈使/劝导句不是"可核查断言"，直接丢弃
_ADVICE = re.compile(r"^(千万|一定|务必|赶紧|切记|记住|别再|请不要|不要|别)")

#: 承接上文的短句（"喝了…""它会…"）并入上一句，避免出现缺主语的残句
_CONTINUATION = re.compile(r"^(喝了|吃了|用了|贴上|戴上|它|这|该|其|就|也|都|还|更|便|即)")

MIN_CLAIM_LEN = 6
SHORT_LEN = 8

#: 否定/反驳标记（判定为"这段文字在反驳该断言"）
_REFUTE_MARKERS = (
    "不得", "禁止", "不能", "不可", "不支持", "无证据", "没有证据", "不成立",
    "不应", "无效", "远低于", "缺乏依据", "未发现", "尚不能", "不会", "无关",
    "不能代替", "不能替代", "不具有",
)

#: 肯定/支撑标记。刻意收窄：像"限值"这种词既不支持也不反驳"是否超标"，
#: 放进来会把中性证据误判成支撑，进而把结论从"不足"推向"真"。
_SUPPORT_MARKERS = (
    "不超过", "应当", "建议", "推荐", "必须", "需要", "有助于",
)

#: 立场判定的最低字面覆盖率：低于此值视为"说的不是同一件事"
MIN_COVERAGE = 0.12


class RuleLLM(BaseLLM):
    provider = "rule"
    model = "rule-v0"

    # ------------------------------------------------------------ 拆解

    def decompose(self, text: str, max_claims: int = 5) -> list[str]:
        segments: list[str] = []
        for sentence in _SENTENCE_SPLIT.split(text):
            sentence = sentence.strip()
            if not sentence:
                continue
            parts = [p.strip() for p in _CLAUSE_SPLIT.split(sentence) if p.strip()]
            for part in parts:
                if _ADVICE.match(part):
                    continue
                if segments and (len(part) < SHORT_LEN or _CONTINUATION.match(part)):
                    segments[-1] = f"{segments[-1]}，{part}"
                    continue
                segments.append(part)
        claims = [s for s in segments if len(s) >= MIN_CLAIM_LEN]
        return claims[: max(1, max_claims)]

    # ------------------------------------------------------------ 立场

    def judge_stance(self, claim: str, span: str) -> Stance:
        if not self._same_topic(claim, span):
            return "neutral"
        if any(m in span for m in _REFUTE_MARKERS):
            return "refute"
        if any(m in span for m in _SUPPORT_MARKERS):
            return "support"
        return "neutral"

    @staticmethod
    def _same_topic(claim: str, span: str) -> bool:
        shared = {t for t in content_tokens(claim) if len(t) >= 2} & {
            t for t in content_tokens(span) if len(t) >= 2
        }
        if not shared:
            return False
        return char_coverage(claim, span) >= MIN_COVERAGE
