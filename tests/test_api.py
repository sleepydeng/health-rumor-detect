"""HTTP 契约测试。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from hrd.pipeline import Engine
from hrd.serving.api import app, set_engine


@pytest.fixture(scope="module")
def client() -> TestClient:
    set_engine(Engine())
    yield TestClient(app)
    set_engine(None)


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_verify_true_case(client: TestClient) -> None:
    resp = client.post("/verify", json={"text": "成年人每天食盐摄入量不要超过5克。"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["verdict"] == "true"
    assert body["meta"]["llm_provider"] == "rule"
    assert body["claims"]


def test_verify_false_case(client: TestClient) -> None:
    resp = client.post("/verify", json={"text": "隔夜白开水亚硝酸盐超标，喝了会致癌。"})
    body = resp.json()
    assert body["verdict"] == "false"
    assert body["evidence"][0]["span"]  # 必须带原文片段


def test_empty_text_rejected_by_validation(client: TestClient) -> None:
    assert client.post("/verify", json={"text": ""}).status_code == 422


def test_request_id_echoed(client: TestClient) -> None:
    resp = client.post(
        "/verify", json={"text": "成年人每天食盐摄入量不要超过5克。", "request_id": "abc"}
    )
    assert resp.json()["request_id"] == "abc"
