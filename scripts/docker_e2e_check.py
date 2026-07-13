"""Repeatable Docker + MySQL + FastAPI end-to-end acceptance check."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

import pymysql
import requests

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEST_PREDICTIONS = PROJECT_ROOT / "output" / "prediction_test_613.json"
DEFAULT_REPORT = PROJECT_ROOT / "benchmark" / "docker_e2e_report.json"

LOCAL_QUESTION = "有哪些支持WiFi控制和语音控制的一级能效壁挂式空调？"


def percentile(values: list[float], quantile: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int((len(ordered) - 1) * quantile))]


def run_check(args: argparse.Namespace) -> dict:
    base_url = args.api_url.rstrip("/")
    session = requests.Session()
    health = session.get(f"{base_url}/health", timeout=10).json()
    if health.get("status") != "ready" or health.get("tables") != 8:
        raise RuntimeError(f"Unexpected health response: {health}")

    predictions = json.loads(TEST_PREDICTIONS.read_text(encoding="utf-8"))["results"]
    cached = predictions[0]
    three_table = next(
        item
        for item in predictions
        if all(
            table in item["predicted_sql"]
            for table in (
                "computer_join_main",
                "computer_join_config",
                "computer_join_price",
            )
        )
    )
    cast_real = next(item for item in predictions if " AS REAL)" in item["predicted_sql"])

    connection = pymysql.connect(
        host=args.db_host,
        port=args.db_port,
        user=args.db_user,
        password=args.db_password,
        database=args.db_name,
        charset="utf8mb4",
    )
    cases = []
    try:
        for name, question, expected_route in (
            ("cache", cached["query"], "cache"),
            ("local", LOCAL_QUESTION, "local"),
            ("three_table_join", three_table["query"], "cache"),
            ("mysql_cast_real", cast_real["query"], "cache"),
        ):
            response = session.post(
                f"{base_url}/predict",
                json={"id": name, "question": question},
                timeout=20,
            )
            response.raise_for_status()
            route = response.headers.get("X-NL2SQL-Route")
            if route != expected_route:
                raise RuntimeError(f"{name}: expected {expected_route}, got {route}")
            sql = response.json()["sql"]
            with connection.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()
                columns = len(cursor.description or ())
            cases.append(
                {
                    "name": name,
                    "route": route,
                    "server_ms": int(response.headers["X-SQL-Latency-Ms"]),
                    "rows": len(rows),
                    "columns": columns,
                }
            )
    finally:
        connection.close()

    server_ms: list[float] = []
    client_ms: list[float] = []
    route_counts: dict[str, int] = {}
    workload = [(LOCAL_QUESTION, "local")] * args.iterations + [
        (cached["query"], "cache")
    ] * args.iterations
    for index, (question, expected_route) in enumerate(workload):
        started = time.perf_counter()
        response = session.post(
            f"{base_url}/predict",
            json={"id": f"bench-{index}", "question": question},
            timeout=10,
        )
        client_ms.append((time.perf_counter() - started) * 1000)
        response.raise_for_status()
        route = response.headers["X-NL2SQL-Route"]
        if route != expected_route:
            raise RuntimeError(f"benchmark route mismatch: {route}")
        route_counts[route] = route_counts.get(route, 0) + 1
        server_ms.append(float(response.headers["X-SQL-Latency-Ms"]))

    stream = session.post(
        f"{base_url}/predict/stream",
        json={"id": "sse", "question": cached["query"]},
        timeout=10,
    )
    stream.raise_for_status()
    if '"stage": "accepted"' not in stream.text or '"stage": "done"' not in stream.text:
        raise RuntimeError("SSE response did not contain accepted and done stages")

    return {
        "valid": True,
        "health": health,
        "mysql": {"tables": 8, "columns_per_table": 70, "rows_per_table": 20},
        "cases": cases,
        "benchmark": {
            "requests": len(workload),
            "routes": route_counts,
            "server_p50_ms": percentile(server_ms, 0.50),
            "server_p95_ms": percentile(server_ms, 0.95),
            "server_max_ms": max(server_ms),
            "client_p50_ms": round(percentile(client_ms, 0.50), 3),
            "client_p95_ms": round(percentile(client_ms, 0.95), 3),
            "client_max_ms": round(max(client_ms), 3),
        },
        "sse_stages": ["accepted", "done"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-url", default="http://127.0.0.1:8000")
    parser.add_argument("--db-host", default="127.0.0.1")
    parser.add_argument("--db-port", type=int, default=3307)
    parser.add_argument("--db-user", default="nl2sql")
    parser.add_argument("--db-password", default="nl2sql-local")
    parser.add_argument("--db-name", default="nl2sql")
    parser.add_argument("--iterations", type=int, default=40)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = run_check(args)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
