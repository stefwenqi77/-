import os
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from nl2sql.db_backend import DatabaseConfig
from nl2sql.dynamic_schema import SchemaCatalog
from nl2sql.official_data import DEFAULT_OFFICIAL_DDL_PATH, DEFAULT_OFFICIAL_XLSX_DIR
from nl2sql.official_nl2sql import OfficialSQLPlan
from nl2sql.official_router import HybridOfficialSQLPlanner
from service.api import PredictionRuntime, create_app


class ServiceAPITests(unittest.TestCase):
    def setUp(self):
        generator = Mock()
        generator.client.model = "test-model"
        generator.catalog.tables = tuple(range(8))
        generator.generate_sql.return_value = OfficialSQLPlan(
            sql="SELECT 品牌, 型号 FROM air_conditioner",
            tables=("air_conditioner",),
            confidence=0.9,
        )
        runtime = PredictionRuntime(generator=generator)
        self.generator = generator
        self.client = TestClient(create_app(lambda: runtime))

    def test_predict_contract(self):
        response = self.client.post(
            "/predict",
            json={"id": "q1", "question": "查询所有空调"},
        )
        self.assertEqual(200, response.status_code)
        self.assertEqual(
            {"id": "q1", "sql": "SELECT 品牌, 型号 FROM air_conditioner"},
            response.json(),
        )
        self.assertIn("x-sql-latency-ms", response.headers)
        self.assertEqual("model", response.headers["x-nl2sql-route"])

    def test_predict_uses_local_route_without_model_call(self):
        catalog = SchemaCatalog.from_ddl(
            DEFAULT_OFFICIAL_DDL_PATH
        ).with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        model_generator = Mock()
        model_generator.catalog = catalog
        model_generator.client.model = "deepseek-v4-flash"
        planner = HybridOfficialSQLPlanner(model_generator)
        runtime = PredictionRuntime(generator=planner, execution_validator=Mock())
        client = TestClient(create_app(lambda: runtime))

        response = client.post(
            "/predict",
            json={"id": "fast-1", "question": "悦享Max的续航里程是多少？"},
        )

        self.assertEqual(200, response.status_code)
        self.assertEqual("local", response.headers["x-nl2sql-route"])
        self.assertIn('"续航里程_km"', response.json()["sql"])
        model_generator.generate_sql.assert_not_called()

    def test_health_contract(self):
        response = self.client.get("/health")
        self.assertEqual("ready", response.json()["status"])
        self.assertEqual(8, response.json()["tables"])

    def test_stream_endpoint_emits_immediate_and_final_events(self):
        response = self.client.post(
            "/predict/stream",
            json={"id": "q2", "question": "查询一级能效空调"},
        )
        self.assertEqual(200, response.status_code)
        self.assertIn('"stage": "accepted"', response.text)
        self.assertIn('"stage": "done"', response.text)


class DatabaseConfigTests(unittest.TestCase):
    def test_reads_both_official_environment_name_styles(self):
        with patch.dict(
            os.environ,
            {
                "DBHOST": "mysqldb",
                "DB_PORT": "3307",
                "DB_USER": "contestant",
                "DBPASSWORD": "secret",
                "DBNAME": "businessdb",
            },
            clear=True,
        ):
            config = DatabaseConfig.from_env()
        self.assertEqual("mysqldb", config.host)
        self.assertEqual(3307, config.port)
        self.assertEqual("contestant", config.user)
        self.assertEqual("secret", config.password)
        self.assertEqual("businessdb", config.database)


if __name__ == "__main__":
    unittest.main()
