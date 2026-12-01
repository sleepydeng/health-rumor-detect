"""大模型层的统一接口。

设计要点：**占位实现与真实模型同签名**。流水线只依赖 ``BaseLLM``，
换成 API 或本地 7B 时调用方一行都不用改（设计文档 4.1 第 5 条）。

职责边界（设计文档 3.1）：大模型只做语言层——拆解、改写、立场判定、生成解释，
**不判断真假**。真假由 decision/rules.py 根据证据等级与立场汇总得出。
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from hrd.common.schema import Stance


class BaseLLM(ABC):
    """语言层能力的最小集合。"""

    #: provider 名称，写入响应 meta
    provider: str = "base"
    #: 模型标识，写入响应 meta
    model: str = "-"

    @abstractmethod
    def decompose(self, text: str, max_claims: int = 5) -> list[str]:
        """把一段文本拆成若干条自包含断言。无法拆出时返回空列表。"""

    @abstractmethod
    def judge_stance(self, claim: str, span: str) -> Stance:
        """判断证据片段相对断言的关系：support / refute / neutral。

        注意这只判断**文字关系**，不判断事实真假。
        """
