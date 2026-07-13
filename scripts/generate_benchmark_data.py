from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from nl2sql.benchmark import write_benchmark_csv


if __name__ == "__main__":
    output = write_benchmark_csv(Path("data") / "benchmark_products.csv", per_category=1000)
    print(f"已生成性能测试模拟数据: {output}")
