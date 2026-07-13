from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.official_data import (  # noqa: E402
    DEFAULT_OFFICIAL_DB_PATH,
    DEFAULT_OFFICIAL_VALIDATION_PATH,
    execute_readonly_query,
    initialize_official_sample_database,
    load_jsonl,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="执行官方验证集 SQL 结果对比")
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--validation", type=Path, default=DEFAULT_OFFICIAL_VALIDATION_PATH)
    parser.add_argument("--database", type=Path, default=DEFAULT_OFFICIAL_DB_PATH)
    parser.add_argument("--rebuild-database", action="store_true")
    return parser.parse_args()


def load_predictions(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if isinstance(payload, list):
        return payload
    for key in ("results", "predictions", "data"):
        if isinstance(payload.get(key), list):
            return payload[key]
    raise ValueError("预测文件必须是数组，或包含 results/predictions/data 数组")


def extract_sql(item: dict[str, Any]) -> str:
    for key in ("predicted_sql", "predictedsql", "sql"):
        value = item.get(key)
        if value:
            return str(value)
    return ""


def parse_latency_seconds(value: Any) -> float | None:
    if value is None:
        return None
    match = re.search(r"[0-9]+(?:\.[0-9]+)?", str(value))
    return float(match.group()) if match else None


def canonical_rows(rows: list[tuple], ordered: bool) -> list[tuple]:
    normalized = [tuple(_normalize_value(value) for value in row) for row in rows]
    if not ordered:
        normalized.sort(key=repr)
    return normalized


def _normalize_value(value: Any) -> Any:
    if isinstance(value, float):
        return round(value, 8)
    return value


def extract_tables(sql: str) -> set[str]:
    return set(
        re.findall(
            r'\b(?:FROM|JOIN)\s+["`\[]?([A-Za-z_][A-Za-z0-9_]*)',
            sql,
            flags=re.IGNORECASE,
        )
    )


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    if args.rebuild_database or not args.database.exists():
        initialize_official_sample_database(db_path=args.database)

    validation = load_jsonl(args.validation)
    predictions = load_predictions(args.predictions)
    by_query = {
        str(item.get("query") or item.get("question") or "").strip(): item
        for item in predictions
    }
    successes = 0
    nonempty_successes = 0
    nonempty_total = 0
    both_empty_matches = 0
    table_set_matches = 0
    failures = []
    error_types: Counter[str] = Counter()
    latencies = []

    for index, gold in enumerate(validation):
        query = str(gold["query"]).strip()
        predicted = by_query.get(query) or (predictions[index] if index < len(predictions) else {})
        predicted_sql = extract_sql(predicted)
        latency = parse_latency_seconds(predicted.get("lantancy", predicted.get("latency")))
        if latency is not None:
            latencies.append(latency)
        if not predicted_sql:
            error_types["missing_sql"] += 1
            failures.append({"index": index, "query": query, "error": "missing_sql"})
            continue
        if extract_tables(predicted_sql) == extract_tables(gold["sql"]):
            table_set_matches += 1
        try:
            _, gold_rows = execute_readonly_query(args.database, gold["sql"])
        except Exception as exc:
            error_types["gold_execution_error"] += 1
            failures.append({"index": index, "query": query, "error": f"gold: {exc}"})
            continue
        try:
            _, predicted_rows = execute_readonly_query(args.database, predicted_sql)
        except Exception as exc:
            error_types["predicted_execution_error"] += 1
            failures.append({"index": index, "query": query, "error": f"predicted: {exc}"})
            continue
        ordered = bool(re.search(r"\bORDER\s+BY\b", gold["sql"], re.IGNORECASE))
        matched = canonical_rows(predicted_rows, ordered) == canonical_rows(gold_rows, ordered)
        if gold_rows:
            nonempty_total += 1
            if matched:
                nonempty_successes += 1
        elif not predicted_rows and matched:
            both_empty_matches += 1
        if matched:
            successes += 1
        else:
            error_types["result_mismatch"] += 1
            failures.append({"index": index, "query": query, "error": "result_mismatch"})

    total = len(validation)
    print(f"Cases: {total}")
    print(f"Execution match: {successes}/{total} ({successes / max(1, total):.1%})")
    print(
        f"Gold-nonempty match: {nonempty_successes}/{nonempty_total} "
        f"({nonempty_successes / max(1, nonempty_total):.1%})"
    )
    print(f"Both-empty matches: {both_empty_matches}")
    print(
        f"Exact table-set match: {table_set_matches}/{total} "
        f"({table_set_matches / max(1, total):.1%})"
    )
    print(f"Failures: {len(failures)}")
    print(f"Error types: {dict(error_types)}")
    if latencies:
        print(f"Average SQL latency: {mean(latencies):.3f}s")
    if failures:
        print("First failures:")
        for row in failures[:10]:
            print(f"- #{row['index']} {row['error']} | {row['query'][:50]}")


if __name__ == "__main__":
    main()
