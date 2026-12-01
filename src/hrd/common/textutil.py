"""中文文本工具：别名归一、分词、字面覆盖率。

为什么需要别名归一：检索采用词面匹配，而谣言与规范文本几乎从不使用同一措辞
（「癌细胞」对「癌症」、「消炎药」对「抗生素」）。不做归一，召回率会低得没有意义。
真实语义匹配靠 T3.11 的微调立场模型，这里只做零成本的兜底。
"""

from __future__ import annotations

import re

import jieba

#: 同义归一表。**只放不会嵌套误伤的长词**：
#: 例如不能把「盐」映射成「食盐」，否则「亚硝酸盐」会被改写成「亚硝酸食」。
ALIASES: dict[str, str] = {
    "恶性肿瘤": "癌症",
    "癌细胞": "癌症",
    "抗癌": "癌症",
    "肿瘤": "癌症",
    "治好": "治愈",
    "根治": "治愈",
    "痊愈": "治愈",
    "消炎药": "抗生素",
    "头孢": "抗生素",
    "阿莫西林": "抗生素",
}

_ALIAS_RE = re.compile(
    "|".join(re.escape(k) for k in sorted(ALIASES, key=len, reverse=True))
)

#: 检索用停用词：只去掉虚词，保留「不」「无」这类可能承载否定的字由标记另行处理
STOPWORDS: frozenset[str] = frozenset(
    {
        "的", "了", "是", "在", "和", "与", "及", "或", "对", "为", "其", "该",
        "这", "那", "有", "也", "就", "都", "而", "并", "等", "个", "种", "被",
        "把", "从", "到", "由", "以", "一个", "一种", "我们", "你们", "他们",
    }
)

_NON_WORD = re.compile(r"[^\w]+")

#: 功能词：本身不承载话题信息，不能作为「两句话在谈同一件事」的证据。
#: 反例（真实踩过）：「量子手环可以调理身体」与「没有证据表明食物可以治疗癌症」
#: 唯一共有的词是「可以」，据此判"同一话题"会把无关证据误判成反驳。
FUNCTION_WORDS: frozenset[str] = frozenset(
    {
        "可以", "可能", "能够", "进行", "具有", "属于", "这样", "那样", "一些",
        "任何", "目前", "已经", "应该", "应当", "需要", "必须", "有助于", "相关",
        "有关", "比较", "非常", "各种", "所有", "哪些", "是否", "如果", "因此",
    }
)


def normalize_aliases(text: str) -> str:
    """把同义表述替换为规范词。"""
    return _ALIAS_RE.sub(lambda m: ALIASES[m.group(0)], text)


def tokens(text: str) -> list[str]:
    """分词并去停用词、去标点。用于 BM25 索引与查询。"""
    out: list[str] = []
    for raw in jieba.lcut(normalize_aliases(text)):
        t = raw.strip()
        if not t or t in STOPWORDS or not _NON_WORD.sub("", t):
            continue
        out.append(t.lower() if t.isascii() else t)
    return out


def content_tokens(text: str) -> list[str]:
    """只保留承载话题信息的词，用于判断两段文字是否在同一话题上。"""
    return [t for t in tokens(text) if t not in FUNCTION_WORDS]


def _char_set(text: str) -> set[str]:
    return {ch for ch in normalize_aliases(text) if not _NON_WORD.fullmatch(ch)}


def char_coverage(query: str, span: str) -> float:
    """查询中的字有多少比例出现在片段里。

    用途：作为「这段证据是否在谈同一件事」的廉价先验，供立场判定使用。
    注意这是词面指标，**不能**当作语义相似度报告。
    """
    q = _char_set(query)
    if not q:
        return 0.0
    return len(q & _char_set(span)) / len(q)
