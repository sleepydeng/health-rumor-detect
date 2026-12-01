"""配置层测试：默认值兜底、yaml 覆盖顺序、环境变量优先级、路径解析与密钥读取。"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from hrd.common.config import (
    DEFAULTS,
    ROOT,
    get_api_key,
    load_config,
    load_dotenv,
    resolve_path,
)

RELEVANT_ENV = (
    "HRD_LLM_PROVIDER",
    "HRD_LLM_MODEL",
    "HRD_STRICT_REVIEW",
    "HRD_EVIDENCE_LIBRARY",
    "DEEPSEEK_API_KEY",
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in RELEVANT_ENV:
        monkeypatch.delenv(key, raising=False)


def _write(dirpath: Path, name: str, text: str) -> None:
    dirpath.mkdir(parents=True, exist_ok=True)
    (dirpath / name).write_text(text, encoding="utf-8")


# ---------------------------------------------------------------- 默认值与合并


def test_loads_repo_config() -> None:
    cfg = load_config()
    assert cfg["engine"]["top_k"] == 8
    assert cfg["llm"]["provider"] == "rule"
    assert cfg["decision"]["cost_fp"] == 10
    assert cfg["_root"] == str(ROOT)
    assert ROOT.name == "health-rumor-detect"


def test_missing_config_dir_falls_back_to_defaults(tmp_path: Path) -> None:
    cfg = load_config(tmp_path / "does-not-exist")
    assert cfg["llm"]["provider"] == DEFAULTS["llm"]["provider"]
    assert cfg["engine"]["top_k"] == DEFAULTS["engine"]["top_k"]


def test_partial_yaml_keeps_other_defaults(tmp_path: Path) -> None:
    _write(tmp_path, "default.yaml", "engine:\n  top_k: 3\n")
    cfg = load_config(tmp_path)
    assert cfg["engine"]["top_k"] == 3
    # 未声明的段仍取内置默认值，不得 KeyError
    assert cfg["decision"]["cost_fp"] == 10
    assert cfg["llm"]["provider"] == "rule"


def test_llm_yaml_overrides_default_yaml(tmp_path: Path) -> None:
    _write(tmp_path, "default.yaml", "llm:\n  model: from-default\n  provider: rule\n")
    _write(tmp_path, "llm.yaml", "model: from-llm\n")
    cfg = load_config(tmp_path)
    assert cfg["llm"]["model"] == "from-llm"
    assert cfg["llm"]["provider"] == "rule"


# ---------------------------------------------------------------- 环境变量优先级


def test_env_overrides_provider(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HRD_LLM_PROVIDER", "api")
    assert load_config()["llm"]["provider"] == "api"


def test_env_overrides_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HRD_LLM_MODEL", "qwen2.5-7b-instruct")
    assert load_config()["llm"]["model"] == "qwen2.5-7b-instruct"


def test_env_overrides_evidence_library(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HRD_EVIDENCE_LIBRARY", "data/evidence/other.jsonl")
    assert load_config()["evidence"]["library"] == "data/evidence/other.jsonl"


@pytest.mark.parametrize("raw,expected", [("true", True), ("1", True), ("0", False), ("no", False)])
def test_strict_review_parsing(
    monkeypatch: pytest.MonkeyPatch, raw: str, expected: bool
) -> None:
    monkeypatch.setenv("HRD_STRICT_REVIEW", raw)
    assert load_config()["decision"]["strict_review"] is expected


def test_unknown_provider_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HRD_LLM_PROVIDER", "gpt")
    with pytest.raises(ValueError, match="llm.provider"):
        load_config()


# ---------------------------------------------------------------- 路径与密钥


def test_resolve_path_relative_uses_repo_root() -> None:
    cfg = load_config()
    p = resolve_path(cfg, "data/evidence/seed_evidence.jsonl")
    assert p.is_absolute()
    assert p == ROOT / "data" / "evidence" / "seed_evidence.jsonl"


def test_resolve_path_absolute_unchanged(tmp_path: Path) -> None:
    cfg = load_config()
    absolute = tmp_path / "x.jsonl"
    assert resolve_path(cfg, absolute) == absolute


def test_get_api_key_reads_configured_env(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = load_config()
    assert get_api_key(cfg) is None
    monkeypatch.setenv("DEEPSEEK_API_KEY", "sk-test-123")
    assert get_api_key(cfg) == "sk-test-123"


# ---------------------------------------------------------------- .env 解析


def test_load_dotenv_sets_missing_but_keeps_existing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# 注释行\nHRD_TEST_NEW=abc\nHRD_TEST_OLD=from_file\n\nBAD_LINE\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("HRD_TEST_OLD", "from_env")
    monkeypatch.delenv("HRD_TEST_NEW", raising=False)

    loaded = load_dotenv(env_file)
    try:
        assert os.environ["HRD_TEST_OLD"] == "from_env"  # 不覆盖已有值
        assert os.environ["HRD_TEST_NEW"] == "abc"
        assert loaded == {"HRD_TEST_NEW": "abc"}
    finally:
        os.environ.pop("HRD_TEST_NEW", None)
