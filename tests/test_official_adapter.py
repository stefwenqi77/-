import ast
import statistics
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from nl2sql.dynamic_schema import SchemaCatalog
from nl2sql.official_data import (
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_VALIDATION_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    execute_readonly_query,
    initialize_official_sample_database,
    load_jsonl,
)
from nl2sql.official_nl2sql import (
    OfficialDeepSeekGenerator,
    retrieve_examples,
    validate_official_sql,
)
from nl2sql.sql_guard import validate_sql_ast
from scripts.predict_official import parse_indices


class OfficialSchemaTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH)

    def test_official_ddl_has_eight_tables_and_seventy_columns_each(self):
        self.assertEqual(8, len(self.catalog.tables))
        self.assertTrue(all(len(table.columns) == 70 for table in self.catalog.tables))

    def test_targeted_prediction_index_parser(self):
        self.assertEqual({2, 4, 7, 8, 9}, parse_indices("2,4,7-9"))
        self.assertIsNone(parse_indices(""))
        with self.assertRaises(ValueError):
            parse_indices("9-7")

    def test_laptop_route_adds_only_required_join_tables(self):
        selected = self.catalog.select_relevant_tables(
            "查询LG笔记本的屏幕亮度和官方指导价"
        )
        names = {table.name for table in selected}
        self.assertEqual(
            {"computer_join_main", "computer_join_config"},
            names,
        )

    def test_explicit_product_domain_does_not_pull_laptop_tables(self):
        cases = {
            "列出空调的品牌和型号": {"air_conditioner"},
            "列出头戴式耳机的品牌和型号": {"headphones"},
            "列出微单相机的品牌和型号": {"digital_camera"},
            "列出电动车的品牌和型号": {"electric_vehicle"},
            "列出台式机的品牌和型号": {"desktop_computer"},
        }
        for question, expected in cases.items():
            with self.subTest(question=question):
                actual = {
                    table.name
                    for table in self.catalog.select_relevant_tables(question)
                }
                self.assertEqual(expected, actual)

    def test_xlsx_entity_index_recalls_model_without_category_word(self):
        indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        selected = indexed.select_relevant_tables("悦享Max用的是什么类型的电池？")
        self.assertIn("electric_vehicle", {table.name for table in selected})

    def test_xlsx_entity_index_preserves_table_and_column_location(self):
        indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        locations = indexed.find_entity_locations("悦享Max用的是什么类型的电池？")
        self.assertIn(
            ("electric_vehicle", "型号", "悦享Max"),
            {(item.table, item.column, item.value) for item in locations},
        )

    def test_validation_candidate_recall_is_complete_with_small_candidate_sets(self):
        indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        missing = []
        candidate_sizes = []
        for index, row in enumerate(load_jsonl(DEFAULT_OFFICIAL_VALIDATION_PATH)):
            raw_tables = row["table"]
            if isinstance(raw_tables, str) and raw_tables.startswith("["):
                gold_tables = set(ast.literal_eval(raw_tables))
            elif isinstance(raw_tables, list):
                gold_tables = set(raw_tables)
            else:
                gold_tables = {str(raw_tables)}
            selected = {
                table.name for table in indexed.select_relevant_tables(row["query"])
            }
            candidate_sizes.append(len(selected))
            if not gold_tables.issubset(selected):
                missing.append((index, gold_tables, selected))
        self.assertEqual([], missing)
        self.assertLessEqual(statistics.mean(candidate_sizes), 2.0)

    def test_question_relevant_enum_hint_uses_complete_database_value(self):
        indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        question = "支持Wi-Fi 6E无线网卡的台式机"
        tables = indexed.select_relevant_tables(question)
        hints = indexed.to_value_hints(tables, question=question)
        self.assertIn("无线网卡标准", hints)
        self.assertIn("Wi-Fi 6E（802.11ax）", hints)

    def test_irrelevant_enum_values_are_not_dumped_into_prompt(self):
        indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        question = "一级能效空调"
        tables = indexed.select_relevant_tables(question)
        hints = indexed.to_value_hints(tables, question=question)
        self.assertNotIn("仪表盘类型", hints)
        self.assertNotIn("无线网卡标准", hints)

    def test_official_sql_validation_uses_schema_whitelist(self):
        validate_official_sql(
            "SELECT 品牌, 型号 FROM air_conditioner WHERE 能效等级 = 1",
            self.catalog,
        )
        with self.assertRaises(ValueError):
            validate_official_sql("SELECT * FROM phone_info", self.catalog)
        with self.assertRaises(ValueError):
            validate_official_sql("SELECT * FROM air_conditioner WHERE 品牌 = ?", self.catalog)
        with self.assertRaises(ValueError):
            validate_official_sql("SELECT 不存在字段 FROM air_conditioner", self.catalog)

    def test_ast_validator_accepts_three_table_join(self):
        sql = (
            "SELECT m.型号名称, c.屏幕亮度nit, p.活动销售价 "
            "FROM computer_join_main m "
            "JOIN computer_join_config c ON m.SKU_ID = c.SKU_ID "
            "JOIN computer_join_price p ON m.SKU_ID = p.SKU_ID"
        )
        result = validate_sql_ast(sql, self.catalog)
        self.assertTrue(result.valid, result.errors)

    def test_example_retrieval_does_not_return_exact_question(self):
        examples = [
            {"query": "查询一级能效空调", "sql": "SELECT 型号 FROM air_conditioner"},
            {"query": "查询二级能效空调", "sql": "SELECT 型号 FROM air_conditioner"},
        ]
        selected = retrieve_examples("查询一级能效空调", examples, limit=2)
        self.assertNotIn("查询一级能效空调", {item["query"] for item in selected})

    def test_example_retrieval_prefers_same_table_and_query_shape(self):
        examples = [
            {
                "query": "降噪深度超过30分贝的耳机有哪些",
                "sql": "SELECT 型号 FROM headphones WHERE 降噪深度_dB > 30",
                "table": "headphones",
                "type": 2,
            },
            {
                "query": "续航最长的耳机是哪款",
                "sql": (
                    "SELECT 型号 FROM headphones "
                    "ORDER BY 耳机续航时长_h DESC LIMIT 1"
                ),
                "table": "headphones",
                "type": 10,
            },
            {
                "query": "价格最高的相机是哪款",
                "sql": (
                    "SELECT 型号 FROM digital_camera "
                    "ORDER BY 价格_元 DESC LIMIT 1"
                ),
                "table": "digital_camera",
                "type": 10,
            },
        ]
        selected = retrieve_examples(
            "降噪最强的耳机是哪款",
            examples,
            limit=2,
            table_names={"headphones"},
        )
        self.assertEqual("续航最长的耳机是哪款", selected[0]["query"])
        self.assertTrue(all(item["table"] == "headphones" for item in selected))

    def test_generator_builds_valid_plan_from_structured_response(self):
        generator = OfficialDeepSeekGenerator(
            api_key="test-key",
            catalog=self.catalog,
            validation_path=None,
        )
        generator.client._post_json = Mock(
            return_value={
                "choices": [
                    {
                        "message": {
                            "content": (
                                '{"sql":"SELECT 品牌, 型号 FROM air_conditioner '
                                "WHERE 能效等级 = 1\","
                                '"tables":["air_conditioner"],"confidence":0.9}'
                            )
                        }
                    }
                ]
            }
        )
        plan = generator.generate_sql("有哪些一级能效空调？")
        self.assertEqual(("air_conditioner",), plan.tables)
        self.assertEqual(0.9, plan.confidence)

    def test_prompt_requires_complete_ordered_select_and_entity_normalization(self):
        generator = OfficialDeepSeekGenerator(
            api_key="test-key",
            catalog=self.catalog,
            validation_path=None,
        )
        prompt = generator._system_prompt(
            "对比两款耳机的品牌、型号和价格",
            self.catalog.select_relevant_tables("耳机品牌型号价格"),
        )
        self.assertIn("SELECT 列顺序严格按照问题中的表达顺序", prompt)
        self.assertIn("品牌前缀通常不是型号值的一部分", prompt)
        self.assertIn("壁挂式、柜式、立柜式属于安装方式", prompt)
        self.assertIn("不要添加问题未要求的 ORDER BY", prompt)

    def test_prompt_includes_question_relevant_complete_enum_value(self):
        indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
        generator = OfficialDeepSeekGenerator(
            api_key="test-key",
            catalog=indexed,
            validation_path=None,
        )
        question = "支持Wi-Fi 6E无线网卡的台式机"
        prompt = generator._system_prompt(
            question,
            indexed.select_relevant_tables(question),
        )
        self.assertIn("Wi-Fi 6E（802.11ax）", prompt)

    def test_generator_repairs_invalid_field_once(self):
        primary_client = Mock()
        primary_client.model = "deepseek-v4-flash"
        primary_client._post_json.return_value = {
            "choices": [{"message": {"content": (
                '{"sql":"SELECT 错误字段 FROM air_conditioner",'
                '"tables":["air_conditioner"],"confidence":0.4}'
            )}}]
        }
        repair_client = Mock()
        repair_client.model = "deepseek-v4-pro"
        repair_client._post_json.return_value = {
            "choices": [{"message": {"content": (
                '{"sql":"SELECT 品牌, 型号 FROM air_conditioner",'
                '"tables":["air_conditioner"],"confidence":0.9}'
            )}}]
        }
        generator = OfficialDeepSeekGenerator(
            api_key="test-key",
            catalog=self.catalog,
            validation_path=None,
            max_repair_attempts=1,
            client=primary_client,
            repair_client=repair_client,
        )
        plan = generator.generate_sql("查询空调品牌和型号")
        self.assertEqual(1, plan.repair_count)
        self.assertIn("品牌", plan.sql)
        primary_client._post_json.assert_called_once()
        repair_client._post_json.assert_called_once()

    def test_generator_repairs_semantic_projection_mismatch_once(self):
        primary_client = Mock(model="deepseek-v4-flash")
        primary_client._post_json.return_value = {
            "choices": [{"message": {"content": (
                '{"sql":"SELECT 品牌, 型号, 续航里程_km '
                'FROM electric_vehicle",'
                '"tables":["electric_vehicle"],"confidence":0.8}'
            )}}]
        }
        repair_client = Mock(model="deepseek-v4-pro")
        repair_client._post_json.return_value = {
            "choices": [{"message": {"content": (
                '{"sql":"SELECT 品牌, 型号, 续航里程_km, 充电时间_h '
                'FROM electric_vehicle",'
                '"tables":["electric_vehicle"],"confidence":0.9}'
            )}}]
        }
        generator = OfficialDeepSeekGenerator(
            api_key="test-key",
            catalog=self.catalog,
            validation_path=None,
            client=primary_client,
            repair_client=repair_client,
        )
        plan = generator.generate_sql(
            "电动车，显示品牌、型号、续航里程和充电时间"
        )
        self.assertEqual(1, plan.repair_count)
        self.assertIn("充电时间_h", plan.sql)
        primary_client._post_json.assert_called_once()
        repair_client._post_json.assert_called_once()

    def test_semantic_audit_detects_missing_requested_select_column(self):
        from nl2sql.official_semantic import audit_sql_semantics

        issues = audit_sql_semantics(
            "电动车，显示品牌、型号、续航里程和充电时间",
            "SELECT 品牌, 型号, 续航里程_km FROM electric_vehicle",
            self.catalog,
        )
        self.assertTrue(
            any(
                issue.code == "missing_projection" and "充电时间_h" in issue.message
                for issue in issues
            )
        )

    def test_semantic_audit_detects_strict_comparison_mismatch(self):
        from nl2sql.official_semantic import audit_sql_semantics

        issues = audit_sql_semantics(
            "防抖级数超过5级的相机",
            "SELECT 型号 FROM digital_camera WHERE 防抖级数_级 >= 5",
            self.catalog,
        )
        self.assertTrue(any(issue.code == "comparison_operator" for issue in issues))

    def test_semantic_audit_accepts_gold_validation_sql(self):
        from nl2sql.official_semantic import audit_sql_semantics

        failures = []
        for index, row in enumerate(load_jsonl(DEFAULT_OFFICIAL_VALIDATION_PATH)):
            issues = audit_sql_semantics(row["query"], row["sql"], self.catalog)
            if issues:
                failures.append((index, issues))
        self.assertEqual([], failures)


class OfficialImportTests(unittest.TestCase):
    def test_imports_all_xlsx_rows_into_temporary_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "official.db"
            report = initialize_official_sample_database(
                db_path=database_path,
                ddl_path=DEFAULT_OFFICIAL_DDL_PATH,
                xlsx_dir=DEFAULT_OFFICIAL_XLSX_DIR,
            )
            self.assertEqual(8, len(report.table_rows))
            self.assertEqual(160, report.total_rows)
            self.assertTrue(all(count == 20 for count in report.table_rows.values()))

    def test_sqlite_sample_supports_common_mysql_functions(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            database_path = Path(temp_dir) / "official.db"
            initialize_official_sample_database(db_path=database_path)
            columns, rows = execute_readonly_query(
                database_path,
                "SELECT YEAR(上市日期), MONTH(上市日期), "
                "SUBSTRING_INDEX(型号名称, ' ', 1) "
                "FROM computer_join_main LIMIT 1",
            )
        self.assertEqual(3, len(columns))
        self.assertEqual(1, len(rows))


if __name__ == "__main__":
    unittest.main()
