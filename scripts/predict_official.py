from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.config import deepseek_api_key, deepseek_model  # noqa: E402
from nl2sql.dynamic_schema import SchemaCatalog  # noqa: E402
from nl2sql.official_data import (  # noqa: E402
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_TEST_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    load_jsonl,
)
from nl2sql.official_nl2sql import OfficialDeepSeekGenerator  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成官方初赛预测 JSON")
    parser.add_argument("--input", type=Path, default=DEFAULT_OFFICIAL_TEST_PATH)
    parser.add_argument(
        "--output",
        type=Path,
        default=PROJECT_ROOT / "output" / "prediction.json",
    )
    parser.add_argument(
        "--metrics-output",
        type=Path,
        default=PROJECT_ROOT / "output" / "prediction_metrics.json",
    )
    parser.add_argument("--ddl", type=Path, default=DEFAULT_OFFICIAL_DDL_PATH)
    parser.add_argument("--team-id", default="请替换为真实团队ID")
    parser.add_argument("--model", default=None)
    parser.add_argument("--limit", type=int, default=0, help="0 表示处理全部问题")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--timeout", type=int, default=15, help="单次 DeepSeek 请求超时秒数")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument(
        "--indices",
        default="",
        help="仅强制重跑指定下标，例如 2,4,7-9；其他记录从现有输出保留",
    )
    parser.add_argument("--checkpoint-every", type=int, default=10)
    return parser.parse_args()


def parse_indices(value: str) -> set[int] | None:
    text = value.strip()
    if not text:
        return None
    selected: set[int] = set()
    for part in text.split(","):
        token = part.strip()
        if "-" in token:
            start_text, end_text = token.split("-", 1)
            start, end = int(start_text), int(end_text)
            if end < start:
                raise ValueError(f"下标范围无效: {token}")
            selected.update(range(start, end + 1))
        else:
            selected.add(int(token))
    if any(index < 0 for index in selected):
        raise ValueError("下标不能为负数")
    return selected


def _question_text(item: dict[str, Any]) -> str:
    return str(item.get("question") or item.get("query") or "").strip()


def _predict_one(
    index: int,
    item: dict[str, Any],
    generator: OfficialDeepSeekGenerator,
) -> tuple[int, dict[str, Any], dict[str, Any]]:
    question_id = str(item.get("id", index))
    question = _question_text(item)
    if not question:
        raise ValueError(f"第 {index + 1} 条记录缺少 question/query")
    error = None
    try:
        plan, timing = generator.generate_sql_with_metrics(question)
        predicted_sql = plan.sql
        repair_count = plan.repair_count
    except Exception as exc:
        predicted_sql = "SELECT 1 WHERE 1 = 0"
        timing = {"first_token_seconds": None, "sql_latency_seconds": None}
        repair_count = 0
        error = str(exc)
    elapsed = timing.get("sql_latency_seconds")
    official_row = {
        "id": question_id,
        "query": question,
        "predicted_sql": predicted_sql,
        "lantancy": f"{elapsed:.3f}s" if elapsed is not None else "0.000s",
    }
    metric_row = {
        "id": question_id,
        "query": question,
        "first_token_seconds": timing.get("first_token_seconds"),
        "sql_latency_seconds": elapsed,
        "repair_count": repair_count,
        "success": error is None,
        "error": error,
    }
    return index, official_row, metric_row


def _load_existing(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    return {
        str(row.get("query", "")).strip(): row
        for row in payload.get("results", [])
        if row.get("query")
    }


def _load_existing_metrics(path: Path) -> dict[str, dict[str, Any]]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    return {
        str(row.get("query", "")).strip(): row
        for row in payload.get("metrics", [])
        if row.get("query")
    }


def _is_fallback_prediction(row: dict[str, Any]) -> bool:
    sql = " ".join(str(row.get("predicted_sql") or "").upper().split())
    return sql in {"SELECT 1 WHERE 1 = 0", "SELECT 1 WHERE 1=0"}


def _write_outputs(
    output: Path,
    metrics_output: Path,
    team_id: str,
    results: list[dict[str, Any] | None],
    metrics: list[dict[str, Any] | None],
) -> None:
    official_rows = [row for row in results if row is not None]
    metric_rows = [row for row in metrics if row is not None]
    output.parent.mkdir(parents=True, exist_ok=True)
    metrics_output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps({"team_id": team_id, "results": official_rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    metrics_output.write_text(
        json.dumps({"team_id": team_id, "metrics": metric_rows}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    api_key = deepseek_api_key()
    if not api_key:
        raise SystemExit("未配置 DEEPSEEK_API_KEY，无法生成官方预测")

    questions = load_jsonl(args.input)
    if args.limit > 0:
        questions = questions[: args.limit]
    catalog = SchemaCatalog.from_ddl(args.ddl).with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
    generator = OfficialDeepSeekGenerator(
        api_key=api_key,
        catalog=catalog,
        model=args.model or deepseek_model(),
        timeout=max(1, args.timeout),
    )
    results: list[dict[str, Any] | None] = [None] * len(questions)
    metrics: list[dict[str, Any] | None] = [None] * len(questions)
    selected_indices = parse_indices(args.indices)
    load_previous = args.resume or selected_indices is not None
    existing = _load_existing(args.output) if load_previous else {}
    existing_metrics = _load_existing_metrics(args.metrics_output) if load_previous else {}
    pending = []
    for index, item in enumerate(questions):
        question = _question_text(item)
        existing_row = existing.get(question)
        existing_metric = existing_metrics.get(question)
        if selected_indices is not None:
            if index in selected_indices:
                pending.append((index, item))
                continue
            if existing_row is None:
                raise RuntimeError(
                    f"--indices 需要现有输出保存未重跑项，第 {index} 条不存在"
                )
            results[index] = existing_row
            metrics[index] = existing_metric or {
                "id": existing_row.get("id", str(index)),
                "query": question,
                "resumed": True,
                "success": True,
            }
            continue
        existing_succeeded = not existing_metric or existing_metric.get("success", True)
        if existing_row and existing_succeeded and not _is_fallback_prediction(existing_row):
            results[index] = existing[question]
            metrics[index] = existing_metric or {
                "id": existing_row.get("id", str(index)),
                "query": question,
                "resumed": True,
                "success": True,
            }
        else:
            pending.append((index, item))

    completed = len(questions) - len(pending)
    workers = max(1, min(args.workers, 16))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        futures = {
            executor.submit(_predict_one, index, item, generator): index
            for index, item in pending
        }
        for future in as_completed(futures):
            index, official_row, metric_row = future.result()
            results[index] = official_row
            metrics[index] = metric_row
            completed += 1
            elapsed = metric_row.get("sql_latency_seconds")
            elapsed_text = f"{elapsed:.3f}s" if isinstance(elapsed, (int, float)) else "failed"
            print(f"[{completed}/{len(questions)}] {elapsed_text} {official_row['query'][:36]}")
            if completed % max(1, args.checkpoint_every) == 0:
                _write_outputs(args.output, args.metrics_output, args.team_id, results, metrics)

    _write_outputs(args.output, args.metrics_output, args.team_id, results, metrics)
    print(f"Prediction file: {args.output}")
    print(f"Metrics file: {args.metrics_output}")


if __name__ == "__main__":
    main()
