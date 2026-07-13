from __future__ import annotations

import argparse
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.official_data import (  # noqa: E402
    DEFAULT_OFFICIAL_DB_PATH,
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    initialize_official_sample_database,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="导入主办方 8 表 XLSX 示例数据")
    parser.add_argument("--database", type=Path, default=DEFAULT_OFFICIAL_DB_PATH)
    parser.add_argument("--ddl", type=Path, default=DEFAULT_OFFICIAL_DDL_PATH)
    parser.add_argument("--xlsx-dir", type=Path, default=DEFAULT_OFFICIAL_XLSX_DIR)
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    report = initialize_official_sample_database(
        db_path=args.database,
        ddl_path=args.ddl,
        xlsx_dir=args.xlsx_dir,
    )
    print(f"Official sample database: {report.database_path}")
    for table_name, row_count in report.table_rows.items():
        print(f"  {table_name}: {row_count} rows")
    print(f"Tables: {len(report.table_rows)}")
    print(f"Total rows: {report.total_rows}")


if __name__ == "__main__":
    main()

