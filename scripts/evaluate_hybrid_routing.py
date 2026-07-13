from __future__ import annotations

import json
import sys
from pathlib import Path
from time import perf_counter
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.dynamic_schema import SchemaCatalog  # noqa: E402
from nl2sql.official_data import (  # noqa: E402
    DEFAULT_OFFICIAL_DB_PATH,
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_VALIDATION_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    execute_readonly_query,
    initialize_official_sample_database,
    load_jsonl,
)
from nl2sql.official_router import LocalOfficialSQLGenerator  # noqa: E402


DEFAULT_REPORT_PATH = PROJECT_ROOT / "benchmark" / "hybrid_routing_report.json"


def evaluate_hybrid_routing(
    cases: list[dict[str, Any]],
    generator: LocalOfficialSQLGenerator,
    db_path: str | Path,
) -> dict[str, Any]:
    local_matches = 0
    local_eligible = 0
    latencies_ms: list[float] = []
    failures: list[dict[str, Any]] = []

    for index, case in enumerate(cases):
        question = str(case["query"])
        started = perf_counter()
        plan = generator.generate_sql(question)
        latencies_ms.append((perf_counter() - started) * 1000)
        if plan is None:
            continue

        local_eligible += 1
        try:
            _, expected_rows = execute_readonly_query(db_path, str(case["sql"]))
            _, actual_rows = execute_readonly_query(db_path, plan.sql)
            matched = _canonical_rows(expected_rows) == _canonical_rows(actual_rows)
        except Exception as exc:
            failures.append(
                {"index": index, "query": question, "error": str(exc), "sql": plan.sql}
            )
            continue
        if matched:
            local_matches += 1
        else:
            failures.append(
                {"index": index, "query": question, "error": "result_mismatch", "sql": plan.sql}
            )

    sorted_latencies = sorted(latencies_ms)
    return {
        "total": len(cases),
        "local_eligible": local_eligible,
        "local_matches": local_matches,
        "fallbacks": len(cases) - local_eligible,
        "local_accuracy": local_matches / max(1, local_eligible),
        "routing_p50_ms": _percentile(sorted_latencies, 0.50),
        "routing_p95_ms": _percentile(sorted_latencies, 0.95),
        "failures": failures,
    }


def _canonical_rows(rows: list[tuple[Any, ...]]) -> list[tuple[Any, ...]]:
    normalized = [
        tuple(round(value, 8) if isinstance(value, float) else value for value in row)
        for row in rows
    ]
    return sorted(normalized, key=repr)


def _percentile(values: list[float], percentile: float) -> float:
    if not values:
        return 0.0
    index = int((len(values) - 1) * percentile)
    return round(values[index], 4)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if not DEFAULT_OFFICIAL_DB_PATH.exists():
        initialize_official_sample_database()
    catalog = SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH).with_xlsx_values(
        DEFAULT_OFFICIAL_XLSX_DIR
    )
    report = evaluate_hybrid_routing(
        load_jsonl(DEFAULT_OFFICIAL_VALIDATION_PATH),
        LocalOfficialSQLGenerator(catalog),
        DEFAULT_OFFICIAL_DB_PATH,
    )
    DEFAULT_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_REPORT_PATH.write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Cases: {report['total']}")
    print(f"Local eligible: {report['local_eligible']}")
    print(
        f"Local execution match: {report['local_matches']}/{report['local_eligible']} "
        f"({report['local_accuracy']:.1%})"
    )
    print(f"Fallbacks: {report['fallbacks']}")
    print(
        f"Routing P50/P95: {report['routing_p50_ms']:.4f}ms / "
        f"{report['routing_p95_ms']:.4f}ms"
    )
    print(f"Report: {DEFAULT_REPORT_PATH}")


if __name__ == "__main__":
    main()
