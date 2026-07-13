from __future__ import annotations

import json
import re
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.dynamic_schema import SchemaCatalog  # noqa: E402
from nl2sql.official_data import (  # noqa: E402
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_VALIDATION_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
)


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
    catalog = SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH).with_xlsx_values(
        DEFAULT_OFFICIAL_XLSX_DIR
    )
    records = [
        json.loads(line)
        for line in DEFAULT_OFFICIAL_VALIDATION_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    hits = 0
    misses = []
    for index, record in enumerate(records):
        expected = extract_tables(record["sql"])
        selected = {
            table.name for table in catalog.select_relevant_tables(record["query"])
        }
        if expected.issubset(selected):
            hits += 1
        else:
            misses.append(
                {
                    "index": index,
                    "query": record["query"],
                    "expected": sorted(expected),
                    "selected": sorted(selected),
                }
            )
    total = len(records)
    print(f"Cases: {total}")
    print(f"Table recall: {hits}/{total} ({hits / max(1, total):.1%})")
    if misses:
        print("Misses:")
        for row in misses[:20]:
            print(
                f"- #{row['index']} {row['query'][:50]} | "
                f"expected={row['expected']} selected={row['selected']}"
            )
        raise SystemExit(1)


if __name__ == "__main__":
    main()

