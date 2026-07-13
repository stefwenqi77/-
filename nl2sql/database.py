import csv
import sqlite3
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB_PATH = PROJECT_ROOT / "products.db"
DEFAULT_SCHEMA_PATH = PROJECT_ROOT / "schema.sql"
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "products.csv"
DEFAULT_SALES_PATH = PROJECT_ROOT / "data" / "sales_report.csv"
DEFAULT_INVENTORY_PATH = PROJECT_ROOT / "data" / "inventory.csv"
DEFAULT_REVIEWS_PATH = PROJECT_ROOT / "data" / "reviews.csv"
DEFAULT_PROMOTIONS_PATH = PROJECT_ROOT / "data" / "promotions.csv"
DEFAULT_TAGS_PATH = PROJECT_ROOT / "data" / "product_tags.csv"
DEFAULT_SOURCES_PATH = PROJECT_ROOT / "data" / "product_sources.csv"
DEFAULT_SPECS_PATH = PROJECT_ROOT / "data" / "product_specs.csv"


def initialize_database(
    db_path: str | Path = DEFAULT_DB_PATH,
    schema_path: str | Path = DEFAULT_SCHEMA_PATH,
    data_path: str | Path = DEFAULT_DATA_PATH,
    sales_path: str | Path = DEFAULT_SALES_PATH,
    inventory_path: str | Path = DEFAULT_INVENTORY_PATH,
    reviews_path: str | Path = DEFAULT_REVIEWS_PATH,
    promotions_path: str | Path = DEFAULT_PROMOTIONS_PATH,
    tags_path: str | Path = DEFAULT_TAGS_PATH,
    sources_path: str | Path = DEFAULT_SOURCES_PATH,
    specs_path: str | Path = DEFAULT_SPECS_PATH,
) -> Path:
    db_path = Path(db_path)
    schema_path = Path(schema_path)
    data_path = Path(data_path)
    sales_path = Path(sales_path)
    inventory_path = Path(inventory_path)
    reviews_path = Path(reviews_path)
    promotions_path = Path(promotions_path)
    tags_path = Path(tags_path)
    sources_path = Path(sources_path)
    specs_path = Path(specs_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(db_path)
    try:
        conn.executescript(schema_path.read_text(encoding="utf-8"))
        _load_products(conn, data_path)
        _load_sales_report(conn, sales_path)
        _load_inventory(conn, inventory_path)
        _load_reviews(conn, reviews_path)
        _load_promotions(conn, promotions_path)
        _load_product_tags(conn, tags_path)
        _load_product_sources(conn, sources_path)
        _load_product_specs(conn, specs_path)
        conn.commit()
    finally:
        conn.close()
    return db_path


def query_database(db_path: str | Path, sql: str, params: tuple[Any, ...] = ()) -> list[dict]:
    conn = sqlite3.connect(db_path)
    try:
        conn.row_factory = sqlite3.Row
        cursor = conn.execute(sql, params)
        return [dict(row) for row in cursor.fetchall()]
    finally:
        conn.close()


def _load_products(conn: sqlite3.Connection, data_path: Path) -> None:
    with data_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            table = row["table_name"]
            if table == "phone_info":
                conn.execute(
                    """
                    INSERT INTO phone_info
                    (model_name, brand, price, battery_capacity, storage, chip, stock, sales)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["model_name"],
                        row["brand"],
                        int(row["price"]),
                        int(row["battery_capacity"]),
                        row["storage"],
                        row.get("chip", ""),
                        int(row["stock"]),
                        int(row["sales"]),
                    ),
                )
            elif table == "laptop_info":
                conn.execute(
                    """
                    INSERT INTO laptop_info
                    (model_name, brand, price, cpu, memory, stock, sales)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["model_name"],
                        row["brand"],
                        int(row["price"]),
                        row["cpu"],
                        row["memory"],
                        int(row["stock"]),
                        int(row["sales"]),
                    ),
                )
            elif table == "earphone_info":
                conn.execute(
                    """
                    INSERT INTO earphone_info
                    (model_name, brand, price, battery_life, noise_cancelling, stock, sales)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        row["model_name"],
                        row["brand"],
                        int(row["price"]),
                        float(row["battery_life"]),
                        row["noise_cancelling"],
                        int(row["stock"]),
                        int(row["sales"]),
                    ),
                )


def _load_sales_report(conn: sqlite3.Connection, sales_path: Path) -> None:
    if not sales_path.exists():
        return
    with sales_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO sales_report
                (product_table, model_name, month, sales_volume, sales_amount)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    row["month"],
                    int(row["sales_volume"]),
                    int(row["sales_amount"]),
                ),
            )


def _load_inventory(conn: sqlite3.Connection, inventory_path: Path) -> None:
    if not inventory_path.exists():
        return
    with inventory_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO inventory
                (product_table, model_name, warehouse, stock, restock_status)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    row["warehouse"],
                    int(row["stock"]),
                    row["restock_status"],
                ),
            )


def _load_reviews(conn: sqlite3.Connection, reviews_path: Path) -> None:
    if not reviews_path.exists():
        return
    with reviews_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO reviews
                (product_table, model_name, rating, review_count, positive_rate, data_note)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    float(row["rating"]),
                    int(row["review_count"]),
                    float(row["positive_rate"]),
                    row["data_note"],
                ),
            )


def _load_promotions(conn: sqlite3.Connection, promotions_path: Path) -> None:
    if not promotions_path.exists():
        return
    with promotions_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO promotions
                (product_table, model_name, promo_price, discount_label, start_date, end_date, data_note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    int(row["promo_price"]),
                    row["discount_label"],
                    row["start_date"],
                    row["end_date"],
                    row["data_note"],
                ),
            )


def _load_product_tags(conn: sqlite3.Connection, tags_path: Path) -> None:
    if not tags_path.exists():
        return
    with tags_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO product_tags
                (product_table, model_name, tag, tag_source)
                VALUES (?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    row["tag"],
                    row["tag_source"],
                ),
            )


def _load_product_sources(conn: sqlite3.Connection, sources_path: Path) -> None:
    if not sources_path.exists():
        return
    with sources_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO product_sources
                (product_table, model_name, source_name, source_url, source_type, collected_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    row["source_name"],
                    row["source_url"],
                    row["source_type"],
                    row["collected_at"],
                ),
            )


def _load_product_specs(conn: sqlite3.Connection, specs_path: Path) -> None:
    if not specs_path.exists():
        return
    with specs_path.open("r", encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        for row in reader:
            conn.execute(
                """
                INSERT INTO product_specs
                (product_table, model_name, release_date, color_options, weight, screen_size, warranty, connectivity, spec_note, image_url)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    row["product_table"],
                    row["model_name"],
                    row["release_date"],
                    row["color_options"],
                    row["weight"],
                    row["screen_size"],
                    row["warranty"],
                    row["connectivity"],
                    row["spec_note"],
                    row.get("image_url", ""),
                ),
            )
