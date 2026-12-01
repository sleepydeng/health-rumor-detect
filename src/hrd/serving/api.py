"""HTTP 入口：单次核验。

两条契约在此处兑现：请求体只有文本（不接收整页 HTML），
响应体是 ``VerdictResult``，字段与 docs/01_design.md 3.5 一致。
"""

from __future__ import annotations

from fastapi import FastAPI

from hrd import __version__
from hrd.common.schema import VerdictResult, VerifyRequest
from hrd.pipeline import Engine

app = FastAPI(
    title="HRD · 健康谣言核验引擎",
    version=__version__,
    description="输入一段健康说法，输出三值判定、谬误/政策标签与可溯源证据。",
)

_engine: Engine | None = None


def get_engine() -> Engine:
    """惰性构造：首次请求时才加载证据库与语言层。"""
    global _engine
    if _engine is None:
        _engine = Engine()
    return _engine


def set_engine(engine: Engine | None) -> None:
    """测试注入用。"""
    global _engine
    _engine = engine


@app.get("/health")
def health() -> dict[str, object]:
    return {"status": "ok", "version": __version__, "engine_loaded": _engine is not None}


@app.post("/verify", response_model=VerdictResult)
def verify(request: VerifyRequest) -> VerdictResult:
    return get_engine().verify(request.text, request.request_id)
