from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any, Iterable

import sqlglot
from sqlglot import expressions as exp


LATENCY_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*s?\s*$", re.IGNORECASE)


def analyze_predictions(
    predictions: dict[str, Any],
    metrics: dict[str, Any] | None = None,
    candidate_counts: Iterable[int] | None = None,
) -> dict[str, Any]:
    """Build a deterministic, JSON-serializable quality report."""
    results = predictions.get("results") or predictions.get("predictions") or []
    sql_values = [str(item.get("predicted_sql") or item.get("sql") or "") for item in results]
    latencies = [
        latency
        for item in results
        if (latency := _parse_latency(item.get("lantancy") or item.get("latency"))) is not None
    ]

    pattern_counts: Counter[str] = Counter()
    table_counts: Counter[str] = Counter()
    parse_errors = 0
    for sql in sql_values:
        try:
            statement = sqlglot.parse_one(sql, read="mysql")
        except Exception:
            parse_errors += 1
            continue
        pattern_counts.update(_sql_patterns(statement))
        table_counts.update(table.name for table in statement.find_all(exp.Table))

    candidate_values = [int(value) for value in candidate_counts or []]
    report: dict[str, Any] = {
        "count": len(results),
        "unique_sql": len(set(sql_values)),
        "duplicate_sql_rows": len(sql_values) - len(set(sql_values)),
        "latency_seconds": _numeric_summary(latencies),
        "sql_length_characters": _numeric_summary([len(sql) for sql in sql_values]),
        "sql_patterns": {
            name: pattern_counts.get(name, 0)
            for name in (
                "join",
                "group_by",
                "order_by",
                "limit",
                "or",
                "like",
                "between",
                "distinct",
                "aggregate",
                "subquery",
                "select_star",
                "cast",
            )
        },
        "parse_errors": parse_errors,
        "tables": dict(sorted(table_counts.items())),
        "candidate_tables": _numeric_summary(candidate_values),
    }
    if metrics is not None:
        report["generation"] = _generation_summary(metrics)
    return report


def _sql_patterns(statement: exp.Expression) -> set[str]:
    patterns: set[str] = set()
    checks = {
        "join": exp.Join,
        "group_by": exp.Group,
        "order_by": exp.Order,
        "limit": exp.Limit,
        "or": exp.Or,
        "like": exp.Like,
        "between": exp.Between,
        "cast": exp.Cast,
    }
    for name, expression_type in checks.items():
        if statement.find(expression_type) is not None:
            patterns.add(name)
    if any(select.args.get("distinct") for select in statement.find_all(exp.Select)):
        patterns.add("distinct")
    if any(isinstance(node, exp.AggFunc) for node in statement.walk()):
        patterns.add("aggregate")
    if sum(1 for _ in statement.find_all(exp.Select)) > 1:
        patterns.add("subquery")
    if statement.find(exp.Star) is not None:
        patterns.add("select_star")
    return patterns


def _generation_summary(metrics: dict[str, Any]) -> dict[str, Any]:
    rows = metrics.get("metrics") or []
    sql_latencies = [
        float(item["sql_latency_seconds"])
        for item in rows
        if item.get("sql_latency_seconds") is not None
    ]
    first_token = [
        float(item["first_token_seconds"])
        for item in rows
        if item.get("first_token_seconds") is not None
    ]
    return {
        "count": len(rows),
        "success": sum(bool(item.get("success")) for item in rows),
        "errors": sum(not bool(item.get("success")) for item in rows),
        "repairs": sum(int(item.get("repair_count") or 0) for item in rows),
        "sql_latency_seconds": _numeric_summary(sql_latencies),
        "first_token_seconds": _numeric_summary(first_token),
    }


def _numeric_summary(values: Iterable[float | int]) -> dict[str, Any]:
    numbers = [float(value) for value in values]
    if not numbers:
        return {"count": 0, "mean": None, "p50": None, "p95": None, "max": None}
    summary: dict[str, Any] = {
        "count": len(numbers),
        "mean": _rounded(mean(numbers)),
        "p50": _rounded(_percentile(numbers, 0.50)),
        "p95": _rounded(_percentile(numbers, 0.95)),
        "max": _rounded(max(numbers)),
    }
    if any(number != int(number) for number in numbers):
        summary.update(
            {
                "over_2": sum(number > 2 for number in numbers),
                "over_5": sum(number > 5 for number in numbers),
                "over_10": sum(number > 10 for number in numbers),
            }
        )
    return summary


def _percentile(values: Iterable[float], fraction: float) -> float:
    ordered = sorted(values)
    position = (len(ordered) - 1) * fraction
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight


def _rounded(value: float) -> float:
    return round(float(value), 6)


def _parse_latency(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    match = LATENCY_PATTERN.match(str(value or ""))
    return float(match.group(1)) if match else None


def _load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def main() -> int:
    parser = argparse.ArgumentParser(description="分析官方 NL2SQL 预测质量与时延")
    parser.add_argument("prediction", type=Path, help="预测 JSON 路径")
    parser.add_argument("--metrics", type=Path, help="可选的生成 metrics JSON")
    parser.add_argument("--output", type=Path, help="可选的诊断报告输出路径")
    args = parser.parse_args()

    report = analyze_predictions(
        _load_json(args.prediction),
        _load_json(args.metrics) if args.metrics else None,
    )
    serialized = json.dumps(report, ensure_ascii=False, indent=2)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
