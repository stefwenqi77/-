"""Run a lightweight latency check for the NL2SQL demo system."""
from __future__ import annotations

import statistics
import sys
from pathlib import Path
from time import perf_counter

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.database import DEFAULT_DB_PATH, initialize_database
from nl2sql.engine import ProductQAEngine
from nl2sql.evaluator import DEFAULT_EVAL_CASES
from nl2sql.validator import is_safe_select


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def percentile(values: list[int], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round((len(ordered) - 1) * pct)))
    return float(ordered[index])


def run_latency_check(repeats: int = 5) -> dict:
    if not DEFAULT_DB_PATH.exists():
        initialize_database(DEFAULT_DB_PATH)

    engine = ProductQAEngine(DEFAULT_DB_PATH)
    timings: list[int] = []
    failures: list[str] = []
    unsafe_sql = 0

    for _ in range(repeats):
        for case in DEFAULT_EVAL_CASES:
            question = getattr(case, "question", case.get("question") if isinstance(case, dict) else "")
            start = perf_counter()
            result = engine.ask(question)
            elapsed_ms = max(1, int((perf_counter() - start) * 1000))
            timings.append(elapsed_ms)

            if result.error:
                failures.append(f"{question}: {result.error}")
            if not is_safe_select(result.sql):
                unsafe_sql += 1

    return {
        "case_count": len(DEFAULT_EVAL_CASES),
        "repeats": repeats,
        "total_queries": len(timings),
        "average_ms": round(statistics.mean(timings), 2) if timings else 0,
        "median_ms": round(statistics.median(timings), 2) if timings else 0,
        "p95_ms": round(percentile(timings, 0.95), 2),
        "max_ms": max(timings) if timings else 0,
        "failures": failures,
        "unsafe_sql": unsafe_sql,
    }


def main() -> None:
    _configure_console()
    report = run_latency_check()
    print("NL2SQL Latency Check")
    print("=" * 32)
    print(f"Cases: {report['case_count']}")
    print(f"Repeats: {report['repeats']}")
    print(f"Total queries: {report['total_queries']}")
    print(f"Average latency: {report['average_ms']} ms")
    print(f"Median latency: {report['median_ms']} ms")
    print(f"P95 latency: {report['p95_ms']} ms")
    print(f"Max latency: {report['max_ms']} ms")
    print(f"Unsafe SQL: {report['unsafe_sql']}")
    if report["failures"]:
        print("\nFailures:")
        for failure in report["failures"]:
            print(f"- {failure}")
    else:
        print("Failures: 0")


if __name__ == "__main__":
    main()
