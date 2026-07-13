from __future__ import annotations

import json
from pathlib import Path
from statistics import mean
from typing import Any, Iterable


def preliminary_latency_score(seconds: float) -> float:
    if seconds <= 0.5:
        return 1.0
    if seconds <= 1.0:
        return max(0.0, 1.0 - 0.5 * (seconds - 0.5))
    if seconds <= 2.0:
        return max(0.0, 0.5 - 0.25 * (seconds - 1.0))
    return 0.0


def semifinal_latency_score(seconds: float) -> float:
    if seconds <= 1.0:
        return 1.0
    if seconds <= 2.0:
        return max(0.0, 1.0 - 0.5 * (seconds - 1.0))
    if seconds <= 4.0:
        return max(0.0, 0.5 - 0.25 * (seconds - 2.0))
    return 0.0


def summarize_latencies(values: Iterable[float]) -> dict[str, float]:
    ordered = sorted(float(value) for value in values)
    if not ordered:
        return {}
    return {
        "count": float(len(ordered)),
        "average": mean(ordered),
        "p50": _percentile(ordered, 0.50),
        "p95": _percentile(ordered, 0.95),
        "max": ordered[-1],
    }


def load_official_metrics(path: str | Path) -> dict[str, Any]:
    metrics_path = Path(path)
    if not metrics_path.exists():
        return {"successful": 0, "first_token": {}, "sql": {}}
    payload = json.loads(metrics_path.read_text(encoding="utf-8-sig"))
    rows = payload.get("metrics", []) if isinstance(payload, dict) else []
    successful = [row for row in rows if isinstance(row, dict) and row.get("success", True)]
    first_tokens = [
        float(row["first_token_seconds"])
        for row in successful
        if row.get("first_token_seconds") is not None
    ]
    sql_latencies = [
        float(row["sql_latency_seconds"])
        for row in successful
        if row.get("sql_latency_seconds") is not None
    ]
    return {
        "successful": len(successful),
        "first_token": summarize_latencies(first_tokens),
        "sql": summarize_latencies(sql_latencies),
    }


def _percentile(ordered: list[float], percentile: float) -> float:
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return ordered[lower] + (ordered[upper] - ordered[lower]) * fraction
