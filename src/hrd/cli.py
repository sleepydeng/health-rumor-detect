"""命令行入口。

    hrd verify --text "隔夜水致癌"
    hrd verify --file data/samples/demo_inputs.jsonl --provider rule
    hrd demo                    # 跑内置的 6 条样例
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Sequence

from hrd import __version__
from hrd.common.config import ROOT, load_dotenv
from hrd.pipeline import Engine

DEMO_FILE = ROOT / "data" / "samples" / "demo_inputs.jsonl"


def _ensure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
            except (ValueError, OSError):
                pass


def _print_result(result, *, compact: bool) -> None:
    if compact:
        print(f"{result.verdict:12s} conf={result.confidence:<5} claims={len(result.claims)} "
              f"evidence={len(result.evidence)} {result.meta.latency_ms}ms")
        return
    payload = result.model_dump(mode="json")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _read_inputs(args: argparse.Namespace) -> list[tuple[str, str]]:
    """返回 [(标签, 文本), ...]。"""
    if args.text:
        return [("--text", args.text)]
    if args.file:
        path = Path(args.file)
        if path.suffix == ".jsonl":
            rows: list[tuple[str, str]] = []
            with path.open(encoding="utf-8") as f:
                for lineno, line in enumerate(f, start=1):
                    line = line.strip()
                    if line:
                        rows.append((f"{path.name}:{lineno}", json.loads(line)["text"]))
            return rows
        return [(path.name, path.read_text(encoding="utf-8"))]
    raise SystemExit("需要 --text 或 --file")


def _cmd_verify(args: argparse.Namespace) -> int:
    if args.provider:
        os.environ["HRD_LLM_PROVIDER"] = args.provider
    engine = Engine()
    for label, text in _read_inputs(args):
        if args.verbose:
            print(f"# {label}\n# {text}\n")
        _print_result(engine.verify(text), compact=args.compact)
    return 0


def _cmd_demo(_: argparse.Namespace) -> int:
    engine = Engine()
    rows = [json.loads(line) for line in DEMO_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    for index, row in enumerate(rows, start=1):
        result = engine.verify(row["text"])
        print(f"[{index}] {row['text']}")
        print(f"    → {result.verdict}  conf={result.confidence}  "
              f"断言 {len(result.claims)} 条 / 证据 {len(result.evidence)} 条  "
              f"{result.meta.latency_ms}ms")
        for claim in result.claims:
            tags = " ".join(claim.fallacies + claim.policy_labels)
            print(f"      · 「{claim.text}」→ {claim.claim_verdict}"
                  + (f"   [{tags}]" if tags else ""))
        if result.abstain_reason:
            print(f"      拒识理由：{result.abstain_reason}")
        print()
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    _ensure_utf8_stdout()
    load_dotenv()

    parser = argparse.ArgumentParser(prog="hrd", description=f"健康谣言核验引擎 v{__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    verify = sub.add_parser("verify", help="核验一段文本或一个文件")
    verify.add_argument("--text", help="待核验文本")
    verify.add_argument("--file", help="文本文件，或每行含 text 字段的 .jsonl")
    verify.add_argument("--provider", choices=["rule", "api"], help="临时覆盖模型来源")
    verify.add_argument("--compact", action="store_true", help="只打印一行摘要")
    verify.add_argument("--verbose", action="store_true", help="打印输入内容")
    verify.set_defaults(func=_cmd_verify)

    demo = sub.add_parser("demo", help="跑内置样例")
    demo.set_defaults(func=_cmd_demo)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
