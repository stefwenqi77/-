from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any, Iterable

from .dynamic_schema import SchemaCatalog


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OFFICIAL_DATA_ROOT = PROJECT_ROOT / "official_data"
DEFAULT_OFFICIAL_DDL_PATH = OFFICIAL_DATA_ROOT / "ddl.sql"
DEFAULT_OFFICIAL_XLSX_DIR = OFFICIAL_DATA_ROOT / "xlsx"
DEFAULT_OFFICIAL_DB_PATH = OFFICIAL_DATA_ROOT / "official_sample.db"
DEFAULT_OFFICIAL_VALIDATION_PATH = OFFICIAL_DATA_ROOT / "validation.jsonl"
DEFAULT_OFFICIAL_TEST_PATH = OFFICIAL_DATA_ROOT / "test.jsonl"


@dataclass(frozen=True)
class ImportReport:
    database_path: Path
    table_rows: dict[str, int]

    @property
    def total_rows(self) -> int:
        return sum(self.table_rows.values())


def load_jsonl(path: str | Path) -> list[dict[str, Any]]:
    records = []
    for line_number, raw_line in enumerate(
        Path(path).read_text(encoding="utf-8-sig").splitlines(), start=1
    ):
        line = raw_line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError as exc:
            raise ValueError(f"JSONL 第 {line_number} 行格式错误: {path}") from exc
    return records


def initialize_official_sample_database(
    db_path: str | Path = DEFAULT_OFFICIAL_DB_PATH,
    ddl_path: str | Path = DEFAULT_OFFICIAL_DDL_PATH,
    xlsx_dir: str | Path = DEFAULT_OFFICIAL_XLSX_DIR,
) -> ImportReport:
    try:
        from openpyxl import load_workbook
    except ImportError as exc:
        raise RuntimeError("导入官方 XLSX 需要安装 openpyxl>=3.1") from exc

    db_path = Path(db_path)
    ddl_path = Path(ddl_path)
    xlsx_dir = Path(xlsx_dir)
    catalog = SchemaCatalog.from_ddl(ddl_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(db_path)
    table_rows: dict[str, int] = {}
    try:
        for table_name in catalog.table_names:
            connection.execute(f'DROP TABLE IF EXISTS "{_quote_identifier(table_name)}"')
        connection.executescript(ddl_path.read_text(encoding="utf-8"))

        for table in catalog.tables:
            workbook_path = xlsx_dir / f"{table.name}.xlsx"
            if not workbook_path.exists():
                raise FileNotFoundError(f"缺少官方示例表: {workbook_path}")
            workbook = load_workbook(workbook_path, read_only=True, data_only=True)
            try:
                worksheet = workbook.active
                rows = worksheet.iter_rows(values_only=True)
                headers = tuple(str(value).strip() for value in next(rows) if value is not None)
                expected = table.column_names
                if headers != expected:
                    raise ValueError(
                        f"{table.name} XLSX 字段与 DDL 不一致: "
                        f"XLSX={len(headers)}, DDL={len(expected)}"
                    )
                placeholders = ", ".join("?" for _ in headers)
                quoted_columns = ", ".join(
                    f'"{_quote_identifier(column)}"' for column in headers
                )
                insert_sql = (
                    f'INSERT INTO "{_quote_identifier(table.name)}" '
                    f"({quoted_columns}) VALUES ({placeholders})"
                )
                values = [tuple(_normalize_cell(value) for value in row) for row in rows]
                if values:
                    connection.executemany(insert_sql, values)
                table_rows[table.name] = len(values)
            finally:
                workbook.close()
        connection.commit()
    finally:
        connection.close()
    return ImportReport(db_path, table_rows)


def execute_readonly_query(
    db_path: str | Path,
    sql: str,
    params: Iterable[Any] = (),
) -> tuple[tuple[str, ...], list[tuple[Any, ...]]]:
    normalized = sql.strip().rstrip(";").strip()
    if not normalized.lower().startswith("select "):
        raise ValueError("官方评测数据库只允许执行 SELECT")
    connection = sqlite3.connect(db_path)
    try:
        _register_mysql_compatibility_functions(connection)
        cursor = connection.execute(normalized, tuple(params))
        columns = tuple(item[0] for item in (cursor.description or ()))
        return columns, cursor.fetchall()
    finally:
        connection.close()


def _register_mysql_compatibility_functions(connection: sqlite3.Connection) -> None:
    connection.create_function("YEAR", 1, lambda value: _date_part(value, 0))
    connection.create_function("MONTH", 1, lambda value: _date_part(value, 1))
    connection.create_function("SUBSTRING_INDEX", 3, _substring_index)


def _date_part(value: Any, index: int) -> int | None:
    if value is None:
        return None
    parts = str(value).strip().split("-")
    try:
        return int(parts[index])
    except (IndexError, ValueError):
        return None


def _substring_index(value: Any, delimiter: Any, count: Any) -> str | None:
    if value is None or delimiter is None:
        return None
    text = str(value)
    separator = str(delimiter)
    try:
        limit = int(count)
    except (TypeError, ValueError):
        return text
    if not separator or limit == 0:
        return ""
    parts = text.split(separator)
    if limit > 0:
        return separator.join(parts[:limit])
    return separator.join(parts[limit:])


def _quote_identifier(value: str) -> str:
    return value.replace('"', '""')


def _normalize_cell(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value
