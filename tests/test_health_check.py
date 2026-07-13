import unittest

from scripts.health_check import collect_project_health, evaluate_health


class HealthCheckTests(unittest.TestCase):
    def test_collect_project_health_reports_current_scale(self):
        health = collect_project_health()

        self.assertGreaterEqual(health["csv_counts"]["products.csv"], 120)
        self.assertGreaterEqual(health["db_counts"]["phone_info"], 50)
        self.assertGreaterEqual(health["db_counts"]["laptop_info"], 35)
        self.assertGreaterEqual(health["db_counts"]["earphone_info"], 35)
        self.assertGreaterEqual(health["image_count"], 70)
        self.assertEqual(health["official"]["table_count"], 8)
        self.assertEqual(health["official"]["xlsx_count"], 8)
        self.assertEqual(health["official"]["validation_count"], 200)
        self.assertEqual(health["official"]["test_count"], 613)
        self.assertTrue(all(count == 70 for count in health["official"]["columns_per_table"]))

    def test_evaluate_health_marks_ready_when_core_assets_exist(self):
        health = collect_project_health()
        status = evaluate_health(health)

        self.assertEqual(status["status"], "ready")
        self.assertEqual(status["blocking_issues"], [])


if __name__ == "__main__":
    unittest.main()
