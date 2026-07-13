from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import mean


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.latency import (  # noqa: E402
    preliminary_latency_score,
    semifinal_latency_score,
    summarize_latencies,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="统计官方预测时延与Latency Score")
    parser.add_argument(
        "--metrics",
        type=Path,
        default=PROJECT_ROOT / "output" / "prediction_metrics.json",
    )
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    payload = json.loads(args.metrics.read_text(encoding="utf-8-sig"))
    rows = payload.get("metrics", [])
    successful = [row for row in rows if row.get("success")]
    sql_values = [
        float(row["sql_latency_seconds"])
        for row in successful
        if isinstance(row.get("sql_latency_seconds"), (int, float))
    ]
    first_values = [
        float(row["first_token_seconds"])
        for row in successful
        if isinstance(row.get("first_token_seconds"), (int, float))
    ]
    print(f"Cases: {len(rows)}")
    print(f"Successful: {len(successful)}")
    print(f"Failed: {len(rows) - len(successful)}")
    _print_summary("SQL generation", summarize_latencies(sql_values))
    _print_summary("First token", summarize_latencies(first_values))
    if sql_values:
        print(
            "Preliminary LS: "
            f"{mean(preliminary_latency_score(value) for value in sql_values):.4f}"
        )
    if first_values:
        print(
            "Semifinal LS: "
            f"{mean(semifinal_latency_score(value) for value in first_values):.4f}"
        )


def _print_summary(label: str, summary: dict[str, float]) -> None:
    if not summary:
        print(f"{label}: no data")
        return
    print(
        f"{label}: avg={summary['average']:.3f}s, "
        f"P50={summary['p50']:.3f}s, P95={summary['p95']:.3f}s, "
        f"max={summary['max']:.3f}s"
    )


if __name__ == "__main__":
    main()

