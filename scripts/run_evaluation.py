from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

from nl2sql.database import DEFAULT_DB_PATH, initialize_database
from nl2sql.evaluator import DEFAULT_EVAL_CASES, evaluate_cases


def main() -> None:
    initialize_database(DEFAULT_DB_PATH)
    report = evaluate_cases(DEFAULT_DB_PATH, DEFAULT_EVAL_CASES)
    print(f"总题数: {report['total']}")
    print(f"通过数: {report['success_count']}")
    print(f"通过率: {report['success_rate']}%")
    print(f"SQL安全通过: {report['safe_sql_count']}")
    print(f"平均耗时: {report['average_elapsed_ms']} ms")
    if report["failures"]:
        print("\n失败样例:")
        for row in report["failures"]:
            print(f"- {row['问题']} | {row['实际类型']} | {row['错误']}")


if __name__ == "__main__":
    main()
