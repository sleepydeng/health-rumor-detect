# 健康谣言检测引擎（HRD）

面向科普健康类网络谣言的两轴诊断与证据核验引擎。对一条健康说法输出：
**可信度判定（真 / 假 / 证据不足）+ 谬误类型 + 政策违规类型 + 可溯源证据**。

> 设计文档：[docs/01_design.md](docs/01_design.md)　标注体系、实验矩阵、TODO 全在那里。

## 当前状态

**里程碑 M0 已达成**：引擎竖切可跑通——`hrd verify` 输入一段文本，输出契约 JSON（判定 + 断言 + 政策标签 + 证据 + 解释）。

| 已就绪 | 尚未开始 |
|---|---|
| 仓库骨架、配置、依赖声明 | 数据集与证据库正式版（T2/T3） |
| 设计文档 v2.0 | 融合模型与基线对比（T4） |
| 数据契约、配置、检索、等级、决策、语言层、流水线、CLI/API，157 个测试 | 实验矩阵 E1–E10（T6） |
| 推理链路端到端可跑（`hrd demo` 6 条样例） | 证据库 26 条待人工核对（`data/evidence/REVIEW_QUEUE.md`） |

**v0.1 的边界**：只验证「输入文本 → 契约 JSON」这条链路通不通。这一版里断言拆解、谬误标签、立场判定都是**占位实现**，证据库只有 26 条且全部未人工核对。**任何人不得用 v0.1 的输出报告任何指标**，详见设计文档 3.6 节。

## 环境要求

| 项 | 要求 | 说明 |
|---|---|---|
| Python | 3.11 – 3.13 | 本机引擎不依赖 torch，3.13 可用；云端训练固定 3.11 |
| 操作系统 | Windows 10+ / Linux / macOS | 开发机是 Windows，CI 用 Linux |
| GPU | **不需要** | 微调与批量推理在云端 24 GB 卡上做 |
| 网络 | 可访问 pypi | HF 直连不通，模型走 ModelScope |
| 模型 API key | 非必需 | 不填时 `provider=rule`，离线可跑 |

## 快速开始

**Windows（PowerShell）**

```powershell
git clone <repo-url>
cd health-rumor-detect
python -m venv .venv
.\.venv\Scripts\python -m pip install -U pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m pytest -q
```

**Linux / macOS**

```bash
git clone <repo-url>
cd health-rumor-detect
python3.11 -m venv .venv
source .venv/bin/activate
pip install -U pip
pip install -e ".[dev]"
pytest -q
```

或直接：

```powershell
.\scripts\dev.ps1 setup    # Windows
make setup                 # Linux / Git Bash
```

## 目录结构

```
configs/      配置：default（阈值与开关）/ llm（模型端点）/ features（消融开关）
data/         数据：evidence（证据库）/ samples（演示输入）/ raw（不入库）
src/hrd/      代码：common schema / evidence 检索 / claims 拆解 / decision 规则 / serving API
scripts/      一次性脚本：build_seed 造种子库、dev.ps1 开发入口
tests/        测试
docs/         设计文档
```

## 协作约定

### 增量交付（硬性约定）

1. **一次只交付一个可验证的增量**：一个模块、一条链路或一个脚本，不并行铺开。
2. **每个增量必须走完四步**：可运行或可测 → 本地验证通过 → 书面报告 → 等确认后再进下一条。
3. **不留半截代码进 `main`**：未完成的模块要么不进主干，要么以「签名完整的占位实现」进入并标注清楚。
4. **每次交付固定报告四项**：做了什么 / 改了哪些文件 / 怎么验证 / 下一步是什么。
5. **范围、依赖、数据结构有变化时先说明再动手**，不允许顺手扩范围。

### 分支与提交

1. **提交前必须 `pytest -q` 全绿**，CI 也会跑，红了不许合。
2. **提交信息**用 `feat: / fix: / docs: / chore: / refactor:` 前缀，正文写清「改了什么、为什么」。
3. **分工边界**：引擎/模型与数据/证据库两条线并行，改动跨边界时先在群里说一声，避免同文件冲突。
4. **数据规则**：
   - `data/raw/` 与 `data/processed/` 不入库（体积大、含原始通报）；
   - `data/evidence/*.jsonl`、`data/samples/` 入库（小文本，需评审）；
   - 单文件 > 10 MB 不许进 git。
5. **密钥规则**：只放 `.env` 或环境变量，`.env` 已被忽略；**任何密钥、token、账号密码不得出现在代码、文档、提交历史里**。
6. **证据核对标记**：证据条目 `reviewed=false` 表示未人工核对原文。改动证据库时如实维护该字段，不得为了「看起来完成」改成 true。

## 常用命令

| 命令 | 作用 |
|---|---|
| `pytest -q` | 跑测试 |
| `hrd verify --text "..."` | 核验一段文本，输出契约 JSON |
| `hrd verify --file data/samples/demo_inputs.jsonl --compact` | 批量核验，一行一条 |
| `hrd demo` | 跑内置 6 条样例，看判定与拒识理由 |
| `python scripts/build_seed.py` | 重新生成 seed 证据库 |
| `python scripts/review_queue.py` | 重新生成证据库核对清单 |
| `uvicorn hrd.serving.api:app --reload` | 本地起 API，`/docs` 有 Swagger |

## 常见问题

**Q：没有 API key 能跑吗？**
能。`configs/llm.yaml` 默认 `provider: rule`，用规则占位跑通链路；配上 key 后改 `HRD_LLM_PROVIDER=api` 即可切换，代码不用动。

**Q：为什么不直接在本机装 torch？**
本机是 Intel 核显，没有 CUDA。训练与批量推理全部在云端 GPU 机上做，本机只跑纯 CPU 的工程部分。

**Q：`pytest` 报找不到 `hrd`？**
用 `pip install -e ".[dev]"` 装成可编辑包；或确认 `pyproject.toml` 里 `pythonpath = ["src"]` 未被改动。
