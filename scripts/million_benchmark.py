from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path
from time import perf_counter


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "benchmark" / "million_products.db"
DEFAULT_REPORT_PATH = PROJECT_ROOT / "benchmark" / "million_benchmark_report.json"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="百万级商品数据与索引压力测试")
    parser.add_argument("--rows", type=int, default=1_000_000)
    parser.add_argument("--database", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--keep-database", action="store_true")
    return parser.parse_args()


def run_benchmark(row_count: int, database_path: Path) -> dict:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    if database_path.exists():
        database_path.unlink()
    connection = sqlite3.connect(database_path)
    try:
        connection.executescript(
            """
            PRAGMA journal_mode=OFF;
            PRAGMA synchronous=OFF;
            PRAGMA temp_store=MEMORY;
            CREATE TABLE benchmark_products (
                id INTEGER PRIMARY KEY,
                category TEXT NOT NULL,
                brand TEXT NOT NULL,
                model_name TEXT NOT NULL,
                price INTEGER NOT NULL,
                rating REAL NOT NULL,
                sales INTEGER NOT NULL,
                stock INTEGER NOT NULL,
                battery_capacity INTEGER NOT NULL
            );
            """
        )
        insert_started = perf_counter()
        insert_sql = """
            INSERT INTO benchmark_products
            (id, category, brand, model_name, price, rating, sales, stock, battery_capacity)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        categories = ("phone", "laptop", "headphones", "camera", "vehicle")
        brands = tuple(f"brand_{index:02d}" for index in range(40))
        batch_size = 50_000
        for start in range(1, row_count + 1, batch_size):
            end = min(row_count + 1, start + batch_size)
            rows = (
                (
                    index,
                    categories[index % len(categories)],
                    brands[index % len(brands)],
                    f"model_{index:07d}",
                    500 + (index * 37) % 19_500,
                    3.0 + ((index * 13) % 200) / 100,
                    (index * 97) % 100_000,
                    (index * 17) % 500,
                    3000 + (index * 19) % 4000,
                )
                for index in range(start, end)
            )
            connection.executemany(insert_sql, rows)
        connection.commit()
        insert_seconds = perf_counter() - insert_started

        index_started = perf_counter()
        connection.executescript(
            """
            CREATE INDEX idx_benchmark_category_price
                ON benchmark_products(category, price);
            CREATE INDEX idx_benchmark_brand
                ON benchmark_products(brand);
            CREATE INDEX idx_benchmark_sales
                ON benchmark_products(sales DESC);
            CREATE INDEX idx_benchmark_filter
                ON benchmark_products(category, price, rating, battery_capacity);
            """
        )
        connection.commit()
        index_seconds = perf_counter() - index_started

        queries = {
            "indexed_price_filter": (
                "SELECT COUNT(*) FROM benchmark_products "
                "WHERE category='phone' AND price BETWEEN 4000 AND 8000"
            ),
            "multi_condition_filter": (
                "SELECT model_name, price, rating FROM benchmark_products "
                "WHERE category='phone' AND price BETWEEN 4000 AND 8000 "
                "AND rating >= 4.5 AND battery_capacity >= 5000 "
                "ORDER BY rating DESC LIMIT 20"
            ),
            "sales_top20": (
                "SELECT model_name, sales FROM benchmark_products "
                "ORDER BY sales DESC LIMIT 20"
            ),
            "brand_aggregation": (
                "SELECT brand, COUNT(*), AVG(price), AVG(sales) "
                "FROM benchmark_products GROUP BY brand ORDER BY AVG(sales) DESC"
            ),
        }
        query_reports = {}
        for name, sql in queries.items():
            samples = []
            rows_returned = 0
            for _ in range(5):
                started = perf_counter()
                rows = connection.execute(sql).fetchall()
                samples.append((perf_counter() - started) * 1000)
                rows_returned = len(rows)
            plan = [row[3] for row in connection.execute(f"EXPLAIN QUERY PLAN {sql}")]
            query_reports[name] = {
                "average_ms": sum(samples) / len(samples),
                "min_ms": min(samples),
                "max_ms": max(samples),
                "rows_returned": rows_returned,
                "query_plan": plan,
            }
        return {
            "row_count": row_count,
            "insert_seconds": insert_seconds,
            "index_seconds": index_seconds,
            "database_size_mb": database_path.stat().st_size / (1024 * 1024),
            "queries": query_reports,
        }
    finally:
        connection.close()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    if args.rows < 1:
        raise SystemExit("--rows 必须大于 0")
    report = run_benchmark(args.rows, args.database)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Rows: {report['row_count']}")
    print(f"Insert: {report['insert_seconds']:.3f}s")
    print(f"Index build: {report['index_seconds']:.3f}s")
    print(f"Database size: {report['database_size_mb']:.2f}MB")
    for name, metrics in report["queries"].items():
        print(
            f"{name}: avg={metrics['average_ms']:.3f}ms, "
            f"max={metrics['max_ms']:.3f}ms"
        )
    print(f"Report: {args.report}")
    if not args.keep_database:
        args.database.unlink(missing_ok=True)
        print("Temporary benchmark database removed.")


if __name__ == "__main__":
    main()

