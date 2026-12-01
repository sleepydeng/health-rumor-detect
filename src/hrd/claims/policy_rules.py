"""政策违规标签（轴一）：关键词命中，只出标签，**不参与真假判定**。

两轴分离是硬要求：一条内容可能"科学上无证据"但同时"违反法条"，
也可能"科学上为假"但"不涉及违规宣称"。把两者混在一起，
既解释不清，也会让"政策分类"退化成第二个真假分类器。

v0.1 只实现 P1–P3；P4（编造虚假健康信息）需要事实性判断、
P5（未标识 AI 生成内容）需要生成元数据，均无法从文本判定，见设计文档 3.4.1。
"""

from __future__ import annotations

import re

#: 一级标签 → 触发式样（正则）
PATTERNS: dict[str, re.Pattern[str]] = {
    # P1 违法宣称疗效：《食品安全法》73/78 条、《广告法》17 条
    "P1": re.compile(
        r"(治愈|根治|治好|药到病除|包治|替代药物|代替药物|替代胰岛素|不用吃药|停药|无需服药)"
    ),
    # P2 虚假广告/绝对化用语：《广告法》28 条
    "P2": re.compile(
        r"(百分百|100%|彻底|绝对|包治|永不复发|无副作用|立竿见影|最强|第一名|史上最)"
    ),
    # P3 冒充权威身份：虚构、无法核实的证明材料
    "P3": re.compile(r"(院士|诺贝尔|央视|国家级|权威专家|军方|祖传|秘方|御用)"),
}


def policy_labels(text: str) -> list[str]:
    """返回命中的政策标签（去重升序）。空列表表示未命中任何违规模式。"""
    hits = [code for code, pattern in PATTERNS.items() if pattern.search(text)]
    return sorted(hits)


def matched_terms(text: str) -> dict[str, list[str]]:
    """返回每个命中标签对应的具体触发词，供解释与人工复核使用。"""
    result: dict[str, list[str]] = {}
    for code, pattern in PATTERNS.items():
        terms = sorted({m.group(0) for m in pattern.finditer(text)})
        if terms:
            result[code] = terms
    return result
