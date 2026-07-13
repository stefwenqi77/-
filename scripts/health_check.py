from __future__ import annotations

import csv
import sqlite3
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.dynamic_schema import SchemaCatalog
from nl2sql.official_data import (
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_TEST_PATH,
    DEFAULT_OFFICIAL_VALIDATION_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    load_jsonl,
)


DATA_DIR = PROJECT_ROOT / "data"
IMAGE_DIR = PROJECT_ROOT / "static" / "images"
DB_PATH = PROJECT_ROOT / "products.db"

CSV_FILES = [
    "products.csv",
    "product_specs.csv",
    "sales_report.csv",
    "inventory.csv",
    "reviews.csv",
    "promotions.csv",
    "product_tags.csv",
    "product_sources.csv",
]

DB_TABLES = [
    "phone_info",
    "laptop_info",
    "earphone_info",
    "sales_report",
    "inventory",
    "reviews",
    "promotions",
    "product_tags",
    "product_sources",
    "product_specs",
]


def _count_csv_rows(path: Path) -> int:
    if not path.exists():
        return 0
    with path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        return sum(1 for _ in csv.DictReader(csv_file))


def _count_db_rows(table: str) -> int:
    if not DB_PATH.exists():
        return 0
    conn = sqlite3.connect(f"file:{DB_PATH}?mode=ro", uri=True)
    try:
        return int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    finally:
        conn.close()


def collect_project_health() -> dict:
    official_catalog = (
        SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH)
        if DEFAULT_OFFICIAL_DDL_PATH.exists()
        else None
    )
    return {
        "project_root": str(PROJECT_ROOT),
        "database_exists": DB_PATH.exists(),
        "csv_counts": {name: _count_csv_rows(DATA_DIR / name) for name in CSV_FILES},
        "db_counts": {table: _count_db_rows(table) for table in DB_TABLES},
        "image_count": len([path for path in IMAGE_DIR.glob("*") if path.is_file()])
        if IMAGE_DIR.exists()
        else 0,
        "official": {
            "ddl_exists": DEFAULT_OFFICIAL_DDL_PATH.exists(),
            "table_count": len(official_catalog.tables) if official_catalog else 0,
            "columns_per_table": [
                len(table.columns) for table in official_catalog.tables
            ]
            if official_catalog
            else [],
            "xlsx_count": len(list(DEFAULT_OFFICIAL_XLSX_DIR.glob("*.xlsx")))
            if DEFAULT_OFFICIAL_XLSX_DIR.exists()
            else 0,
            "validation_count": len(load_jsonl(DEFAULT_OFFICIAL_VALIDATION_PATH))
            if DEFAULT_OFFICIAL_VALIDATION_PATH.exists()
            else 0,
            "test_count": len(load_jsonl(DEFAULT_OFFICIAL_TEST_PATH))
            if DEFAULT_OFFICIAL_TEST_PATH.exists()
            else 0,
        },
    }


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def evaluate_health(health: dict) -> dict:
    issues: list[str] = []
    if not health["database_exists"]:
        issues.append("products.db is missing. Run python init_db.py first.")
    if health["csv_counts"].get("products.csv", 0) < 100:
        issues.append("products.csv has fewer than 100 product rows.")
    for table in ("phone_info", "laptop_info", "earphone_info"):
        if health["db_counts"].get(table, 0) <= 0:
            issues.append(f"{table} has no rows.")
    if health["image_count"] < 50:
        issues.append("static/images has fewer than 50 product images.")
    official = health.get("official", {})
    if official.get("table_count") != 8:
        issues.append("official_data DDL must contain 8 tables.")
    if official.get("xlsx_count") != 8:
        issues.append("official_data/xlsx must contain 8 workbooks.")
    if official.get("validation_count") != 200:
        issues.append("official validation set must contain 200 records.")
    if official.get("test_count") != 613:
        issues.append("official test set must contain 613 records.")
    if official.get("columns_per_table") and not all(
        count == 70 for count in official["columns_per_table"]
    ):
        issues.append("each official table must contain 70 columns.")
    return {
        "status": "ready" if not issues else "needs_attention",
        "blocking_issues": issues,
    }


def main() -> int:
    _configure_console()
    health = collect_project_health()
    status = evaluate_health(health)
    print("NL2SQL Project Health Check")
    print("=" * 32)
    print(f"Project: {health['project_root']}")
    print(f"Database exists: {health['database_exists']}")
    print(f"Image files: {health['image_count']}")
    print("\nCSV rows:")
    for name, count in health["csv_counts"].items():
        print(f"  {name}: {count}")
    print("\nDatabase rows:")
    for table, count in health["db_counts"].items():
        print(f"  {table}: {count}")
    official = health["official"]
    print("\nOfficial dataset:")
    print(f"  DDL tables: {official['table_count']}")
    print(f"  XLSX files: {official['xlsx_count']}")
    print(f"  Validation cases: {official['validation_count']}")
    print(f"  Test cases: {official['test_count']}")
    print(f"\nStatus: {status['status']}")
    for issue in status["blocking_issues"]:
        print(f"- {issue}")
    return 0 if status["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
