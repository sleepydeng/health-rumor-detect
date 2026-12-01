"""语言层测试。

规则占位用真实语料验证；API 客户端用本机 stub 服务验证——
这样「没有密钥也能证明接入层是对的」，等拿到 key 只需换配置。
"""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from hrd.common.config import load_config
from hrd.llm import ApiLLM, LLMError, RuleLLM, build_llm

SPAN_DEBUNK = "隔夜菜和隔夜水中亚硝酸盐含量远低于危害剂量，正常食用不会因亚硝酸盐致癌。"
SPAN_LIMIT = "生活饮用水中亚硝酸盐（以 N 计）的限值为 1 mg/L。"
SPAN_SALT = "成年人每天食盐摄入量不超过 5 g。"
SPAN_SUPPLEMENT = "保健食品不是药物，不能代替药物治疗疾病。"


# ================================================================ 规则占位


class TestRuleLLM:
    llm = RuleLLM()

    def test_decompose_merges_short_clause_and_drops_advice(self) -> None:
        claims = self.llm.decompose("隔夜白开水亚硝酸盐超标，喝了会致癌，千万不要再喝。")
        assert claims == ["隔夜白开水亚硝酸盐超标，喝了会致癌"]

    def test_decompose_keeps_numbered_claim(self) -> None:
        claims = self.llm.decompose("成年人每天食盐摄入量不要超过5克。")
        assert claims == ["成年人每天食盐摄入量不要超过5克"]

    def test_decompose_respects_max_claims(self) -> None:
        text = "。".join(["第一条断言内容比较长", "第二条断言内容比较长", "第三条断言内容比较长"])
        assert len(self.llm.decompose(text, max_claims=2)) == 2

    def test_decompose_empty_text(self) -> None:
        assert self.llm.decompose("") == []
        assert self.llm.decompose("。！？") == []

    def test_stance_refute_on_debunk(self) -> None:
        assert self.llm.judge_stance("隔夜水亚硝酸盐超标会致癌", SPAN_DEBUNK) == "refute"

    def test_stance_support_on_guideline(self) -> None:
        assert self.llm.judge_stance("成年人每天食盐摄入量不要超过5克", SPAN_SALT) == "support"

    def test_stance_neutral_when_unrelated(self) -> None:
        assert self.llm.judge_stance("量子能量手环可以调理身体", SPAN_DEBUNK) == "neutral"

    def test_stance_neutral_on_bare_limit(self) -> None:
        """「限值为 1 mg/L」既不支持也不反驳「是否超标」，必须判 neutral。

        这条测试守着一个具体的坑：如果把"限值"当成支撑标记，
        中性的限量条文会被误判为 support，结论就会从"不足"被推向"真"。
        """
        assert self.llm.judge_stance("隔夜水亚硝酸盐超标致癌", SPAN_LIMIT) == "neutral"

    def test_stance_refute_on_cannot_replace(self) -> None:
        assert self.llm.judge_stance("保健食品能代替药物治疗疾病", SPAN_SUPPLEMENT) == "refute"

    def test_claims_are_not_judged_by_model(self) -> None:
        """立场只看证据文字，不看断言本身是否含"不能"这类词。"""
        assert self.llm.judge_stance("不能吃隔夜水会致癌", SPAN_LIMIT) == "neutral"


# ================================================================ API 客户端


class _StubHandler(BaseHTTPRequestHandler):
    reply = staticmethod(lambda body: (200, '{"claims": ["占位"]}'))
    calls: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802 - 标准库接口
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        type(self).calls.append(body)
        status, content = type(self).reply(body)
        data = json.dumps({"choices": [{"message": {"content": content}}]}).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        pass


@pytest.fixture()
def stub_url():
    _StubHandler.calls = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), _StubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}/v1"
    finally:
        server.shutdown()
        server.server_close()


def _client(base_url: str, max_retries: int = 2) -> ApiLLM:
    return ApiLLM(
        model="stub-model",
        base_url=base_url,
        api_key="sk-test",
        timeout_s=5,
        max_retries=max_retries,
    )


class TestApiLLM:
    def test_decompose_parses_json(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(
            lambda body: (200, '{"claims": ["断言甲", "断言乙"]}')
        )
        assert _client(stub_url).decompose("任意文本") == ["断言甲", "断言乙"]

    def test_decompose_tolerates_fenced_output(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(
            lambda body: (200, '```json\n{"claims": ["甲"]}\n```')
        )
        assert _client(stub_url).decompose("任意文本") == ["甲"]

    def test_decompose_caps_max_claims(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(
            lambda body: (200, '{"claims": ["a", "b", "c"]}')
        )
        assert _client(stub_url).decompose("x", max_claims=2) == ["a", "b"]

    def test_stance_parsed(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(lambda body: (200, '{"stance": "refute"}'))
        assert _client(stub_url).judge_stance("断言", "证据") == "refute"

    def test_stance_rejects_illegal_value(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(lambda body: (200, '{"stance": "maybe"}'))
        with pytest.raises(LLMError, match="stance"):
            _client(stub_url).judge_stance("断言", "证据")

    def test_request_shape(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(lambda body: (200, '{"claims": []}'))
        _client(stub_url).decompose("要拆的文本")
        sent = _StubHandler.calls[0]
        assert sent["model"] == "stub-model"
        assert sent["temperature"] == 0.0
        assert [m["role"] for m in sent["messages"]] == ["system", "user"]
        assert "要拆的文本" in sent["messages"][1]["content"]

    def test_retries_then_succeeds(self, stub_url: str) -> None:
        state = {"n": 0}

        def reply(body):
            state["n"] += 1
            return (500, "boom") if state["n"] == 1 else (200, '{"claims": ["甲"]}')

        _StubHandler.reply = staticmethod(reply)
        assert _client(stub_url).decompose("x") == ["甲"]
        assert state["n"] == 2

    def test_raises_after_retries(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(lambda body: (500, "boom"))
        with pytest.raises(LLMError, match="HTTP 500"):
            _client(stub_url, max_retries=1).decompose("x")

    def test_non_json_output_raises(self, stub_url: str) -> None:
        _StubHandler.reply = staticmethod(lambda body: (200, "我觉得这条是假的"))
        with pytest.raises(LLMError, match="JSON"):
            _client(stub_url, max_retries=0).decompose("x")

    def test_empty_base_url_rejected(self) -> None:
        with pytest.raises(ValueError, match="base_url"):
            ApiLLM(model="m", base_url="", api_key="k")


# ================================================================ 工厂


def test_factory_builds_rule_llm() -> None:
    cfg = load_config()
    assert isinstance(build_llm(cfg), RuleLLM)


def test_factory_api_without_key_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    cfg = load_config()
    cfg["llm"]["provider"] = "api"
    with pytest.raises(RuntimeError, match="DEEPSEEK_API_KEY"):
        build_llm(cfg)


def test_factory_api_with_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test")
    cfg = load_config()
    cfg["llm"]["provider"] = "api"
    llm = build_llm(cfg)
    assert isinstance(llm, ApiLLM)
    assert llm.model == cfg["llm"]["model"]
