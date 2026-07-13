import json
import tempfile
import unittest
from pathlib import Path

from nl2sql.db_backend import DatabaseConfig, MySQLConnectionPool
from scripts.build_final_report_pdf import load_content, profile_is_complete
from scripts.million_benchmark import run_benchmark
from scripts.predict_official import _is_fallback_prediction
from scripts.import_official_mysql import parameterized_identifier


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class FakeConnection:
    def __init__(self):
        self.ping_count = 0
        self.closed = False

    def ping(self, reconnect=True):
        self.ping_count += 1

    def close(self):
        self.closed = True


class FakePool(MySQLConnectionPool):
    def _create_connection(self):
        return FakeConnection()


class DeploymentTests(unittest.TestCase):
    def test_mysql_import_escapes_percent_in_parameterized_identifiers(self):
        self.assertEqual("`总谐波失真率_%%`", parameterized_identifier("总谐波失真率_%"))

    def test_competition_launcher_uses_unified_official_app(self):
        launcher = (PROJECT_ROOT / "启动竞赛系统.bat").read_text(encoding="utf-8")
        self.assertIn("NL2SQL_DEFAULT_DATA_SOURCE=official", launcher)
        self.assertIn("streamlit run app.py", launcher)
        self.assertNotIn("app_competition.py", launcher)
        self.assertNotIn("build_competition_db.py", launcher)

    def test_resume_recognizes_fallback_sql_for_retry(self):
        self.assertTrue(
            _is_fallback_prediction({"predicted_sql": "SELECT 1 WHERE 1 = 0"})
        )
        self.assertTrue(
            _is_fallback_prediction({"predicted_sql": " select  1 where 1=0 "})
        )
        self.assertFalse(
            _is_fallback_prediction({"predicted_sql": "SELECT 品牌 FROM phone"})
        )

    def test_mysql_pool_reuses_released_connection(self):
        pool = FakePool(DatabaseConfig(pool_size=2))
        first = pool.acquire()
        pool.release(first)
        second = pool.acquire()
        self.assertIs(first, second)
        self.assertGreaterEqual(second.ping_count, 1)
        pool.release(second)
        pool.close()
        self.assertTrue(second.closed)

    def test_dockerfile_exposes_required_service_contract(self):
        dockerfile = (PROJECT_ROOT / "Dockerfile").read_text(encoding="utf-8")
        self.assertIn("EXPOSE 8000", dockerfile)
        self.assertIn('"0.0.0.0"', dockerfile)
        self.assertIn('"service.api:app"', dockerfile)

    def test_docker_compose_bootstraps_official_mysql_before_api(self):
        compose = (PROJECT_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        self.assertIn("mysql:8.0", compose)
        self.assertIn("scripts/import_official_mysql.py", compose)
        self.assertIn("service.api:app", compose)
        self.assertIn("condition: service_healthy", compose)

    def test_docker_context_keeps_validated_prediction_cache(self):
        dockerignore = (PROJECT_ROOT / ".dockerignore").read_text(encoding="utf-8")
        self.assertIn("!output/prediction_test_613.json", dockerignore)
        self.assertIn("!output/prediction_val_flash_200.json", dockerignore)

    def test_small_benchmark_executes_all_query_shapes(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            report = run_benchmark(2_000, Path(temp_dir) / "benchmark.db")
        self.assertEqual(2_000, report["row_count"])
        self.assertEqual(4, len(report["queries"]))

    def test_report_profile_blocks_fake_final_submission(self):
        profile, content = load_content(
            PROJECT_ROOT / "reports" / "report_profile.json",
            PROJECT_ROOT / "reports" / "FinalProject报告草稿.md",
        )
        self.assertFalse(profile_is_complete(profile))
        self.assertIn("请填写姓名", content)


if __name__ == "__main__":
    unittest.main()
