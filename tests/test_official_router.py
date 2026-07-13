import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from nl2sql.dynamic_schema import (
    ColumnSchema,
    EntityLocation,
    SchemaCatalog,
    TableSchema,
)
from nl2sql.official_data import DEFAULT_OFFICIAL_DDL_PATH, DEFAULT_OFFICIAL_XLSX_DIR
from nl2sql.official_data import DEFAULT_OFFICIAL_DB_PATH
from nl2sql.official_nl2sql import OfficialSQLPlan
from nl2sql.official_engine import OfficialQAEngine
from nl2sql.official_router import (
    HybridOfficialSQLPlanner,
    LocalOfficialSQLGenerator,
    OfficialPredictionCache,
    UnavailableOfficialModelGenerator,
)
from scripts.evaluate_hybrid_routing import evaluate_hybrid_routing


class LocalOfficialSQLGeneratorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = SchemaCatalog.from_ddl(
            DEFAULT_OFFICIAL_DDL_PATH
        ).with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        cls.generator = LocalOfficialSQLGenerator(cls.catalog)

    def test_generates_explicit_entity_attribute_query(self):
        plan = self.generator.generate_sql("悦享Max的续航里程是多少？")
        self.assertIsNotNone(plan)
        self.assertEqual(("electric_vehicle",), plan.tables)
        self.assertIn('SELECT "续航里程_km"', plan.sql)
        self.assertIn('WHERE "型号" = \'悦享Max\'', plan.sql)
        self.assertEqual(1.0, plan.confidence)

    def test_infers_unseen_model_from_known_brand_for_single_attribute(self):
        plan = self.generator.generate_sql(
            "开利42QHC018FS的制冷剂充注量是多少公斤？"
        )
        self.assertIsNotNone(plan)
        self.assertIn('SELECT "制冷剂充注量_kg"', plan.sql)
        self.assertIn('WHERE "型号" = \'42QHC018FS\'', plan.sql)

    def test_infers_unseen_camera_model_from_known_brand(self):
        plan = self.generator.generate_sql("奥林巴斯E-400的快门速度范围是什么？")
        self.assertIsNotNone(plan)
        self.assertEqual(("digital_camera",), plan.tables)
        self.assertIn('WHERE "型号" = \'E-400\'', plan.sql)

    def test_does_not_infer_model_for_comparison_question(self):
        self.assertIsNone(
            self.generator.generate_sql("比较富士X-E4和佳能EOS R10的传感器尺寸")
        )

    def test_escapes_single_quote_in_entity_value(self):
        catalog = SchemaCatalog(
            [TableSchema("products", (ColumnSchema("型号", "TEXT"), ColumnSchema("价格", "REAL")))],
            entity_locations=[EntityLocation("products", "型号", "O'Brien")],
        )
        plan = LocalOfficialSQLGenerator(catalog).generate_sql("O'Brien的价格是多少？")
        self.assertIsNotNone(plan)
        self.assertIn("O''Brien", plan.sql)

    def test_returns_none_for_ambiguous_entity_location(self):
        catalog = SchemaCatalog(
            [
                TableSchema("one", (ColumnSchema("型号", "TEXT"), ColumnSchema("价格", "REAL"))),
                TableSchema("two", (ColumnSchema("型号", "TEXT"), ColumnSchema("价格", "REAL"))),
            ],
            entity_locations=[
                EntityLocation("one", "型号", "共享型号"),
                EntityLocation("two", "型号", "共享型号"),
            ],
        )
        self.assertIsNone(LocalOfficialSQLGenerator(catalog).generate_sql("共享型号的价格"))

    def test_returns_none_for_brand_only_entity_match(self):
        catalog = SchemaCatalog(
            [TableSchema("products", (ColumnSchema("品牌", "TEXT"), ColumnSchema("价格", "REAL")))],
            entity_locations=[EntityLocation("products", "品牌", "示例品牌")],
        )
        self.assertIsNone(LocalOfficialSQLGenerator(catalog).generate_sql("示例品牌的价格"))

    def test_returns_none_for_multiple_distinct_entities(self):
        catalog = SchemaCatalog(
            [TableSchema("products", (ColumnSchema("型号", "TEXT"), ColumnSchema("价格", "REAL")))],
            entity_locations=[
                EntityLocation("products", "型号", "Model-A"),
                EntityLocation("products", "型号", "Model-B"),
            ],
        )
        self.assertIsNone(
            LocalOfficialSQLGenerator(catalog).generate_sql("比较Model-A和Model-B的价格")
        )

    def test_returns_none_when_no_output_field_is_explicit(self):
        self.assertIsNone(self.generator.generate_sql("悦享Max怎么样？"))

    def test_returns_none_for_laptop_tables_in_first_slice(self):
        catalog = SchemaCatalog(
            [
                TableSchema(
                    "computer_join_main",
                    (ColumnSchema("型号名称", "TEXT"), ColumnSchema("官方指导价", "REAL")),
                )
            ],
            entity_locations=[
                EntityLocation("computer_join_main", "型号名称", "测试笔记本")
            ],
        )
        self.assertIsNone(
            LocalOfficialSQLGenerator(catalog).generate_sql("测试笔记本的官方指导价")
        )

    def test_curated_official_demo_question_runs_locally(self):
        plan = self.generator.generate_sql(
            "有哪些支持WiFi控制和语音控制的一级能效壁挂式空调？"
        )
        self.assertIsNotNone(plan)
        self.assertEqual("local", plan.route)
        self.assertEqual(("air_conditioner",), plan.tables)
        self.assertIn('"WiFi控制" = \'是\'', plan.sql)
        self.assertIn('"能效等级" = 1', plan.sql)

    def test_curated_laptop_demo_question_uses_safe_join_locally(self):
        plan = self.generator.generate_sql(
            "想买还在售的LG笔记本，屏幕刷新率至少240Hz且亮度不低于400nit，按官方指导价升序排列。"
        )
        self.assertIsNotNone(plan)
        self.assertEqual("local", plan.route)
        self.assertEqual(
            ("computer_join_main", "computer_join_config"),
            plan.tables,
        )
        self.assertIn("JOIN", plan.sql)
        self.assertIn("ORDER BY", plan.sql)

    def test_evaluation_reports_eligible_accuracy_and_fallbacks(self):
        report = evaluate_hybrid_routing(
            [
                {
                    "query": "悦享Max的续航里程是多少？",
                    "sql": (
                        "SELECT 续航里程_km FROM electric_vehicle "
                        "WHERE 型号 = '悦享Max'"
                    ),
                },
                {
                    "query": "哪些电动车适合长途通勤？",
                    "sql": "SELECT 品牌 FROM electric_vehicle",
                },
            ],
            self.generator,
            DEFAULT_OFFICIAL_DB_PATH,
        )
        self.assertEqual(2, report["total"])
        self.assertEqual(1, report["local_eligible"])
        self.assertEqual(1, report["local_matches"])
        self.assertEqual(1, report["fallbacks"])


class HybridOfficialSQLPlannerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = SchemaCatalog.from_ddl(
            DEFAULT_OFFICIAL_DDL_PATH
        ).with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)

    def build_planner(self):
        model = Mock()
        model.catalog = self.catalog
        model.client = Mock(model="deepseek-v4-flash")
        model.generate_sql.return_value = OfficialSQLPlan(
            sql="SELECT 品牌 FROM electric_vehicle",
            tables=("electric_vehicle",),
            confidence=0.8,
        )
        return HybridOfficialSQLPlanner(model), model

    def test_local_hit_avoids_model_call(self):
        planner, model = self.build_planner()
        validator = Mock()
        plan = planner.generate_sql("悦享Max的续航里程是多少？", validator)
        self.assertEqual("local", plan.route)
        model.generate_sql.assert_not_called()
        validator.assert_called_once_with(plan.sql)

    def test_validated_prediction_cache_avoids_model_call(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "predictions.json"
            path.write_text(
                json.dumps(
                    {
                        "results": [
                            {
                                "query": "查询一级能效空调",
                                "predicted_sql": (
                                    "SELECT 品牌, 型号 FROM air_conditioner "
                                    "WHERE 能效等级 = 1"
                                ),
                            }
                        ]
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            planner, model = self.build_planner()
            planner.prediction_cache = OfficialPredictionCache.from_files(
                self.catalog, [path]
            )
            validator = Mock()
            plan = planner.generate_sql("查询一级能效空调", validator)
        self.assertEqual("cache", plan.route)
        self.assertEqual(("air_conditioner",), plan.tables)
        model.generate_sql.assert_not_called()
        validator.assert_called_once_with(plan.sql)

    def test_unsupported_question_calls_model_once(self):
        planner, model = self.build_planner()
        plan = planner.generate_sql("哪些电动车适合长途通勤？")
        self.assertEqual("model", plan.route)
        model.generate_sql.assert_called_once()

    def test_offline_planner_still_answers_local_question(self):
        offline = UnavailableOfficialModelGenerator(self.catalog)
        planner = HybridOfficialSQLPlanner(offline)
        plan = planner.generate_sql("悦享Max的续航里程是多少？")
        self.assertEqual("local", plan.route)

    def test_offline_planner_explains_model_requirement_only_for_new_complex_query(self):
        offline = UnavailableOfficialModelGenerator(self.catalog)
        planner = HybridOfficialSQLPlanner(offline)
        with self.assertRaisesRegex(RuntimeError, "DeepSeek"):
            planner.generate_sql("分析所有品类中价格和性能的复杂关系")

    def test_local_validation_failure_falls_back_to_model(self):
        planner, model = self.build_planner()
        validator = Mock(side_effect=RuntimeError("database rejected SQL"))
        plan = planner.generate_sql("悦享Max的续航里程是多少？", validator)
        self.assertEqual("model", plan.route)
        self.assertIn("database rejected SQL", plan.fallback_reason)
        model.generate_sql.assert_called_once()

    @patch("nl2sql.official_engine.execute_readonly_query")
    def test_official_engine_records_local_route(self, execute_query):
        execute_query.side_effect = [(["续航里程_km"], [(60,)]), (["续航里程_km"], [(60,)])]
        planner, model = self.build_planner()
        result = OfficialQAEngine(planner).ask("悦享Max的续航里程是多少？")
        self.assertIsNone(result.error)
        self.assertEqual("local", result.route)
        self.assertIn("本地快速路径", result.source)
        model.generate_sql.assert_not_called()

    def test_stream_table_recall_event_contains_string_names(self):
        planner, _ = self.build_planner()
        event = next(OfficialQAEngine(planner).ask_stream("查询空调品牌"))
        self.assertEqual("table_recall", event["stage"])
        self.assertTrue(event["tables"])
        self.assertTrue(all(isinstance(name, str) for name in event["tables"]))


if __name__ == "__main__":
    unittest.main()
