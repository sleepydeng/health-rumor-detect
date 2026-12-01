"""按配置构建语言层。切换模型只改 ``configs/llm.yaml`` 或环境变量，调用方不变。"""

from __future__ import annotations

from typing import Any, Mapping

from hrd.common.config import get_api_key
from hrd.llm.api import ApiLLM
from hrd.llm.base import BaseLLM
from hrd.llm.rule import RuleLLM


def build_llm(cfg: Mapping[str, Any]) -> BaseLLM:
    section = cfg["llm"]
    provider = section["provider"]

    if provider == "rule":
        return RuleLLM()

    if provider == "api":
        api_key = get_api_key(cfg)
        if not api_key:
            env_name = section.get("api_key_env") or "DEEPSEEK_API_KEY"
            raise RuntimeError(
                f"provider=api 但未设置环境变量 {env_name}；"
                "可先置 HRD_LLM_PROVIDER=rule 离线运行"
            )
        return ApiLLM(
            model=section["model"],
            base_url=section["base_url"],
            api_key=api_key,
            temperature=float(section.get("temperature", 0.0)),
            timeout_s=int(section.get("timeout_s", 60)),
            max_retries=int(section.get("max_retries", 2)),
        )

    raise ValueError(f"未知 llm.provider={provider!r}")
