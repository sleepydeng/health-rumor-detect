"""配置加载：内置默认值 ← default.yaml ← llm.yaml ← 环境变量，后者覆盖前者。

设计取舍：
- **内置默认值兜底**：配置文件缺段或缺字段时不得让调用方 KeyError，
  否则一个新克隆的仓库少改一个 yaml 就崩。
- **不做缓存**：配置很小，且测试需要「改环境变量后立即生效」。
- **仓库根由模块位置推出**，与当前工作目录无关，避免从不同目录运行时路径漂移。
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Mapping

import yaml

#: 仓库根目录（src/hrd/common/config.py → 上溯三级）
ROOT = Path(__file__).resolve().parents[3]

VALID_PROVIDERS: frozenset[str] = frozenset({"rule", "api"})

#: 内置默认值：任何一项缺失都能跑起来
DEFAULTS: dict[str, Any] = {
    "engine": {"version": "0.1.0", "top_k": 8, "max_claims": 5},
    "decision": {
        "cost_fp": 10,
        "cost_fn": 1,
        "min_refute_grade": "C",
        "strict_review": False,
    },
    "evidence": {
        "library": "data/evidence/seed_evidence.jsonl",
        "stale_years": 5,
    },
    "llm": {
        "provider": "rule",
        "model": "",
        "base_url": "",
        "api_key_env": "DEEPSEEK_API_KEY",
        "temperature": 0.0,
        "max_retries": 2,
        "timeout_s": 60,
    },
}


def _merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """递归合并：override 的叶子覆盖 base，dict 逐层下钻。"""
    out = dict(base)
    for k, v in override.items():
        if isinstance(v, Mapping) and isinstance(out.get(k), Mapping):
            out[k] = _merge(dict(out[k]), v)
        else:
            out[k] = v
    return out


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return data if isinstance(data, dict) else {}


def _as_bool(v: str) -> bool:
    return v.strip().lower() in ("1", "true", "yes", "on")


def load_dotenv(path: str | Path | None = None) -> dict[str, str]:
    """极简 .env 解析。**不覆盖**已存在的环境变量，避免测试与 CI 被文件劫持。"""
    p = Path(path) if path else ROOT / ".env"
    loaded: dict[str, str] = {}
    if not p.exists():
        return loaded
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        if not key or key in os.environ:
            continue
        os.environ[key] = value
        loaded[key] = value
    return loaded


def load_config(config_dir: str | Path | None = None) -> dict[str, Any]:
    """加载配置。config_dir 缺省为仓库 ``configs/``。"""
    cdir = Path(config_dir) if config_dir else ROOT / "configs"

    cfg = _merge(DEFAULTS, _read_yaml(cdir / "default.yaml"))
    # llm.yaml 的键是平铺的（provider/model/base_url…），必须并入 llm 段
    cfg["llm"] = _merge(dict(cfg["llm"]), _read_yaml(cdir / "llm.yaml"))

    # 环境变量优先级最高：便于 CI、临时实验与「同一份代码切模型」
    if v := os.getenv("HRD_LLM_PROVIDER"):
        cfg["llm"]["provider"] = v
    if v := os.getenv("HRD_LLM_MODEL"):
        cfg["llm"]["model"] = v
    if v := os.getenv("HRD_STRICT_REVIEW"):
        cfg["decision"]["strict_review"] = _as_bool(v)
    if v := os.getenv("HRD_EVIDENCE_LIBRARY"):
        cfg["evidence"]["library"] = v

    provider = cfg["llm"]["provider"]
    if provider not in VALID_PROVIDERS:
        raise ValueError(
            f"未知 llm.provider={provider!r}，合法值 {sorted(VALID_PROVIDERS)}"
        )

    cfg["_root"] = str(ROOT)
    return cfg


def resolve_path(cfg: Mapping[str, Any], p: str | Path) -> Path:
    """把配置里的相对路径解析为绝对路径；绝对路径原样返回。"""
    path = Path(p)
    return path if path.is_absolute() else Path(cfg["_root"]) / path


def get_api_key(cfg: Mapping[str, Any]) -> str | None:
    """按配置的 api_key_env 取密钥；未设置时返回 None（调用方负责报错）。"""
    name = cfg["llm"].get("api_key_env") or "DEEPSEEK_API_KEY"
    value = os.getenv(name, "").strip()
    return value or None
