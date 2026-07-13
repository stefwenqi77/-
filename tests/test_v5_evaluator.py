import tempfile
import unittest
from pathlib import Path

from nl2sql.database import initialize_database
from nl2sql.evaluator import DEFAULT_EVAL_CASES, evaluate_cases


class V5EvaluatorTests(unittest.TestCase):
    def test_default_eval_cases_cover_core_categories(self):
        categories = {case.category for case in DEFAULT_EVAL_CASES}

        self.assertIn("精确查询", categories)
        self.assertIn("多表查询", categories)
        self.assertIn("自由问法", categories)
        self.assertIn("安全测试", categories)

    def test_evaluate_cases_reports_metrics_and_failures(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)

            report = evaluate_cases(db_path, DEFAULT_EVAL_CASES)

            self.assertGreaterEqual(report["total"], 8)
            self.assertIn("success_rate", report)
            self.assertIn("average_elapsed_ms", report)
            self.assertIn("llm_fallback_count", report)
            self.assertIn("safe_sql_count", report)
            self.assertEqual(report["unsafe_sql_count"], 0)
            self.assertGreaterEqual(report["success_count"], 6)
            self.assertTrue(report["cases"])


if __name__ == "__main__":
    unittest.main()
