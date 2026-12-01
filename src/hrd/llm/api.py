"""OpenAI 兼容接口的模型客户端。

用标准库 urllib 实现，不引入 openai SDK：依赖越少，换机器越不容易出问题，
且任何兼容 /v1/chat/completions 的服务（DeepSeek、通义、vLLM 本地部署）都能直接用。
"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request

from hrd.common.schema import Stance
from hrd.llm import prompts
from hrd.llm.base import BaseLLM

_JSON_BLOCK = re.compile(r"\{.*\}", re.S)
VALID_STANCES = ("support", "refute", "neutral")


class LLMError(RuntimeError):
    """模型调用失败：网络、HTTP 状态、返回格式均归入此类。"""


def _extract_json(text: str) -> dict:
    """从模型输出里取出 JSON 对象；允许被 ```json 包裹或前后带解释文字。"""
    text = text.strip()
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        match = _JSON_BLOCK.search(text)
        if not match:
            raise LLMError(f"模型输出不含 JSON：{text[:120]!r}") from None
        try:
            obj = json.loads(match.group(0))
        except json.JSONDecodeError as exc:
            raise LLMError(f"模型输出 JSON 无法解析：{text[:120]!r}") from exc
    if not isinstance(obj, dict):
        raise LLMError(f"模型输出不是 JSON 对象：{text[:120]!r}")
    return obj


class ApiLLM(BaseLLM):
    provider = "api"

    def __init__(
        self,
        *,
        model: str,
        base_url: str,
        api_key: str,
        temperature: float = 0.0,
        timeout_s: int = 60,
        max_retries: int = 2,
    ) -> None:
        if not base_url:
            raise ValueError("base_url 为空，无法创建 ApiLLM")
        self.model = model
        self._endpoint = base_url.rstrip("/") + "/chat/completions"
        self._api_key = api_key
        self._temperature = temperature
        self._timeout = timeout_s
        self._max_retries = max(0, max_retries)

    # ------------------------------------------------------------ HTTP

    def _chat(self, system: str, user: str) -> str:
        body = json.dumps(
            {
                "model": self.model,
                "temperature": self._temperature,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            },
            ensure_ascii=False,
        ).encode("utf-8")

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            request = urllib.request.Request(
                self._endpoint,
                data=body,
                method="POST",
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
            )
            try:
                with urllib.request.urlopen(request, timeout=self._timeout) as resp:
                    payload = json.loads(resp.read().decode("utf-8"))
                return payload["choices"][0]["message"]["content"]
            except urllib.error.HTTPError as exc:
                last_error = LLMError(f"HTTP {exc.code}: {exc.reason}")
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = LLMError(f"网络错误：{exc}")
            except (KeyError, IndexError, json.JSONDecodeError) as exc:
                last_error = LLMError(f"响应格式异常：{exc}")

            if attempt < self._max_retries:
                time.sleep(0.2 * (attempt + 1))

        raise last_error or LLMError("模型调用失败")

    # ------------------------------------------------------------ 能力

    def decompose(self, text: str, max_claims: int = 5) -> list[str]:
        raw = self._chat(
            prompts.DECOMPOSE_SYSTEM, prompts.decompose_user(text, max_claims)
        )
        data = _extract_json(raw)
        claims = data.get("claims")
        if not isinstance(claims, list):
            raise LLMError(f"拆解结果缺少 claims 数组：{raw[:120]!r}")
        cleaned = [str(c).strip() for c in claims if str(c).strip()]
        return cleaned[: max(1, max_claims)]

    def judge_stance(self, claim: str, span: str) -> Stance:
        raw = self._chat(prompts.STANCE_SYSTEM, prompts.stance_user(claim, span))
        data = _extract_json(raw)
        stance = str(data.get("stance", "")).strip().lower()
        if stance not in VALID_STANCES:
            raise LLMError(f"非法 stance：{stance!r}")
        return stance  # type: ignore[return-value]
