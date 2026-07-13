import csv
from pathlib import Path


BENCHMARK_HEADER = [
    "table_name",
    "model_name",
    "brand",
    "price",
    "primary_metric",
    "stock",
    "sales",
    "data_note",
]


def generate_benchmark_rows(per_category: int = 1000) -> list[dict]:
    rows: list[dict] = []
    categories = [
        ("phone_info", "Benchmark Phone", "BenchPhone", 999, 4500),
        ("laptop_info", "Benchmark Laptop", "BenchBook", 3999, 16),
        ("earphone_info", "Benchmark Earphone", "BenchAudio", 199, 8),
    ]
    for table_name, prefix, brand, base_price, metric in categories:
        for index in range(1, per_category + 1):
            rows.append(
                {
                    "table_name": table_name,
                    "model_name": f"{prefix} {index:05d}",
                    "brand": brand,
                    "price": base_price + (index % 80) * 10,
                    "primary_metric": metric + (index % 20),
                    "stock": 5 + (index % 90),
                    "sales": 50 + (index * 7) % 1200,
                    "data_note": "synthetic_benchmark_only",
                }
            )
    return rows


def write_benchmark_csv(path: str | Path, per_category: int = 1000) -> Path:
    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    rows = generate_benchmark_rows(per_category=per_category)
    with output_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=BENCHMARK_HEADER)
        writer.writeheader()
        writer.writerows(rows)
    return output_path
