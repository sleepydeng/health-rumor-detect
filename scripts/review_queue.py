"""生成证据库人工核对清单（data/evidence/REVIEW_QUEUE.md）。

用途：把「哪些证据还没被人看过」变成一张可勾选的表，避免 seed 库被当成事实库。
核对完成后，把该条的 ``reviewed`` 改为 true 再重新运行本脚本。

运行：python scripts/review_queue.py
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "evidence" / "seed_evidence.jsonl"
OUT = ROOT / "data" / "evidence" / "REVIEW_QUEUE.md"

#: 这些来源类型没有原文链接，出处与日期最可能是占位值
HIGH_PRIORITY_TYPES = {"debunk"}


def load() -> list[dict]:
    rows = []
    with SRC.open(encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def main() -> None:
    rows = load()
    todo = [r for r in rows if not r.get("reviewed")]
    done = len(rows) - len(todo)

    high = [r for r in todo if r["doc_type"] in HIGH_PRIORITY_TYPES]
    normal = [r for r in todo if r["doc_type"] not in HIGH_PRIORITY_TYPES]

    by_type = Counter(r["doc_type"] for r in rows)

    lines = [
        "# 证据库人工核对清单",
        "",
        "> 由 `scripts/review_queue.py` 生成，**不要手工改本文件**。",
        "> 核对完成后修改 `seed_evidence.jsonl` 中该条的 `reviewed` 字段，再重新运行脚本。",
        "",
        f"- 总计：**{len(rows)}** 条",
        f"- 已核对：{done} 条",
        f"- 待核对：**{len(todo)}** 条（其中高优先 {len(high)} 条）",
        "",
        "按来源类型分布：" + "，".join(f"{k} {v}" for k, v in sorted(by_type.items())),
        "",
        "全库均未填 `url` 字段，核对时顺带补上原文链接。",
        "",
        "## 每条都要核的三件事",
        "",
        "1. **条款号是否存在**：文档编号、条款编号是否对应真实条文；",
        "2. **措辞是否逐字一致**：证据片段必须是原文，改一个字都可能改变结论；",
        "3. **发布日期与发布主体**：主体是否就是发布机构，日期是否准确。",
        "",
        "## 高优先：出处与日期可能是占位值",
        "",
        "辟谣类条目没有可直接引用的原文链接，`doc_id` 与 `publish_date` 为建库时的占位值，"
        "**在核对前不得被引用**。",
        "",
        "| 状态 | evidence_id | 文档 | 条款 | 片段（截断） |",
        "|---|---|---|---|---|",
    ]

    for r in high:
        span = r["span"].replace("|", "\\|")
        lines.append(
            f"| ☐ | `{r['evidence_id']}` | {r['doc_id']} | {r.get('clause_no') or '—'} | {span[:36]}… |"
        )

    lines += [
        "",
        "## 其余待核对",
        "",
        "| 状态 | evidence_id | 文档 | 条款 | 片段（截断） |",
        "|---|---|---|---|---|",
    ]
    for r in normal:
        span = r["span"].replace("|", "\\|")
        lines.append(
            f"| ☐ | `{r['evidence_id']}` | {r['doc_id']} | {r.get('clause_no') or '—'} | {span[:36]}… |"
        )

    lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(todo)} 条待核对)")


if __name__ == "__main__":
    main()
