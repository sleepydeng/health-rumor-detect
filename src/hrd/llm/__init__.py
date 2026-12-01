"""语言层：统一接口、规则占位与 OpenAI 兼容客户端。"""

from hrd.llm.api import ApiLLM, LLMError
from hrd.llm.base import BaseLLM
from hrd.llm.factory import build_llm
from hrd.llm.rule import RuleLLM

__all__ = ["ApiLLM", "BaseLLM", "LLMError", "RuleLLM", "build_llm"]
