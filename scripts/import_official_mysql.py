"""Idempotently import the official eight-table XLSX sample into MySQL."""
from __future__ import annotations

import math
import sys
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.db_backend import DatabaseConfig
from nl2sql.dynamic_schema import ColumnSchema, SchemaCatalog, TableSchema
from nl2sql.official_data import DEFAULT_OFFICIAL_DDL_PATH, DEFAULT_OFFICIAL_XLSX_DIR


def mysql_type(column: ColumnSchema) -> str:
    data_type = column.data_type.upper()
    if "INT" in data_type:
        return "BIGINT"
    if any(token in data_type for token in ("REAL", "FLOAT", "DOUBLE", "DECIMAL")):
        return "DOUBLE"
    return "TEXT"


def create_table_sql(table: TableSchema) -> str:
    columns = ", ".join(
        f"{quote_identifier(column.name)} {mysql_type(column)} NULL"
        for column in table.columns
    )
    return f"CREATE TABLE {quote_identifier(table.name)} ({columns}) CHARACTER SET utf8mb4"


def connect_with_retry(config: DatabaseConfig, attempts: int = 30):
    import pymysql

    last_error: Exception | None = None
    for _ in range(attempts):
        try:
            return pymysql.connect(
                host=config.host,
                port=config.port,
                user=config.user,
                password=config.password,
                database=config.database,
                charset="utf8mb4",
                autocommit=False,
                connect_timeout=config.connect_timeout,
            )
        except Exception as exc:
            last_error = exc
            time.sleep(2)
    raise RuntimeError(f"MySQL did not become ready: {last_error}")


def import_official_mysql() -> dict[str, int]:
    from openpyxl import load_workbook

    catalog = SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH)
    config = DatabaseConfig.from_env()
    connection = connect_with_retry(config)
    counts: dict[str, int] = {}
    try:
        with connection.cursor() as cursor:
            for table in catalog.tables:
                cursor.execute(f"DROP TABLE IF EXISTS {quote_identifier(table.name)}")
                cursor.execute(create_table_sql(table))
                workbook_path = DEFAULT_OFFICIAL_XLSX_DIR / f"{table.name}.xlsx"
                workbook = load_workbook(workbook_path, read_only=True, data_only=True)
                try:
                    rows = workbook.active.iter_rows(values_only=True)
                    headers = tuple(str(value).strip() for value in next(rows))
                    if headers != table.column_names:
                        raise ValueError(f"{table.name} XLSX headers do not match DDL")
                    values = [tuple(normalize_cell(value) for value in row) for row in rows]
                    placeholders = ", ".join(["%s"] * len(headers))
                    # PyMySQL applies Python %-formatting to parameterized SQL.
                    # Literal percent signs in identifiers therefore need doubling
                    # in this INSERT string (for example 总谐波失真率_%).
                    columns = ", ".join(parameterized_identifier(value) for value in headers)
                    if values:
                        cursor.executemany(
                            f"INSERT INTO {quote_identifier(table.name)} ({columns}) "
                            f"VALUES ({placeholders})",
                            values,
                        )
                    counts[table.name] = len(values)
                finally:
                    workbook.close()
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return counts


def quote_identifier(value: str) -> str:
    return "`" + value.replace("`", "``") + "`"


def parameterized_identifier(value: str) -> str:
    return quote_identifier(value).replace("%", "%%")


def normalize_cell(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def main() -> None:
    counts = import_official_mysql()
    print(f"Imported {len(counts)} official tables / {sum(counts.values())} rows")


if __name__ == "__main__":
    main()
