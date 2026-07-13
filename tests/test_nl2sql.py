import sqlite3
import tempfile
import unittest
from pathlib import Path

from nl2sql.database import initialize_database
from nl2sql.conversation import ConversationHistory, ConversationTurn
from nl2sql.engine import ProductQAEngine
from nl2sql.explainer import explain_sql
from nl2sql.llm import DeepSeekClient, LLMQueryPlan
from nl2sql.parser import parse_question
from nl2sql.validator import is_safe_select


class NL2SQLCoreTests(unittest.TestCase):
    def test_parse_battery_filter_question(self):
        parsed = parse_question("哪些手机电池容量大于 5000mAh？")

        self.assertEqual(parsed.table, "phone_info")
        self.assertEqual(parsed.query_type, "filter")
        self.assertEqual(parsed.field, "battery_capacity")
        self.assertEqual(parsed.operator, ">")
        self.assertEqual(parsed.value, 5000)

    def test_generate_price_sql_for_named_product(self):
        engine = ProductQAEngine()

        result = engine.generate("联想 ThinkBook 14+ 的价格是多少？")

        self.assertIn("SELECT model_name, price", result.sql)
        self.assertIn("FROM laptop_info", result.sql)
        self.assertIn("model_name LIKE", result.sql)

    def test_rejects_unsafe_sql(self):
        self.assertTrue(is_safe_select("SELECT * FROM phone_info WHERE price < 3000"))
        self.assertFalse(is_safe_select("DROP TABLE phone_info"))
        self.assertFalse(is_safe_select("SELECT * FROM phone_info; DELETE FROM phone_info"))

    def test_execute_generated_count_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("一共有多少款手机？")

            self.assertEqual(result.parsed.table, "phone_info")
            self.assertIn("COUNT", result.sql)
            conn = sqlite3.connect(db_path)
            try:
                expected_count = conn.execute("SELECT COUNT(*) FROM phone_info").fetchone()[0]
            finally:
                conn.close()
            self.assertEqual(result.rows[0]["total_count"], expected_count)
            self.assertIn(f"共有 {expected_count} 款手机", result.answer)

    def test_execute_noise_cancelling_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("有哪些支持降噪的耳机？")

            self.assertEqual(result.parsed.table, "earphone_info")
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("支持降噪", result.answer)

    def test_execute_required_demo_questions(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            cases = [
                ("AirPods Pro 2 还有库存吗？", "stock", "earphone_info", "库存数量"),
                ("价格低于 3000 元的手机有哪些？", "filter", "phone_info", "符合条件"),
                ("最贵的笔记本电脑价格是多少？", "max", "laptop_info", "最贵"),
                ("销量最高的手机有哪些？", "rank", "phone_info", "销量最高"),
                ("续航大于 7 小时的耳机有哪些？", "filter", "earphone_info", "符合条件"),
                ("库存低于 10 的耳机有哪些？", "inventory_filter", "earphone_info", "库存低于"),
            ]

            for question, query_type, table, answer_fragment in cases:
                with self.subTest(question=question):
                    result = engine.ask(question)
                    self.assertEqual(result.parsed.query_type, query_type)
                    self.assertEqual(result.parsed.table, table)
                    self.assertIsNone(result.error)
                    self.assertGreaterEqual(len(result.rows), 1)
                    self.assertIn(answer_fragment, result.answer)

    def test_expanded_seed_data_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)

            conn = sqlite3.connect(db_path)
            try:
                phone_count = conn.execute("SELECT COUNT(*) FROM phone_info").fetchone()[0]
                laptop_count = conn.execute("SELECT COUNT(*) FROM laptop_info").fetchone()[0]
                earphone_count = conn.execute("SELECT COUNT(*) FROM earphone_info").fetchone()[0]
            finally:
                conn.close()

            self.assertGreaterEqual(phone_count, 30)
            self.assertGreaterEqual(laptop_count, 20)
            self.assertGreaterEqual(earphone_count, 20)

    def test_business_tables_are_seeded(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)

            conn = sqlite3.connect(db_path)
            try:
                sales_count = conn.execute("SELECT COUNT(*) FROM sales_report").fetchone()[0]
                inventory_count = conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0]
                review_count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
                promotion_count = conn.execute("SELECT COUNT(*) FROM promotions").fetchone()[0]
                tag_count = conn.execute("SELECT COUNT(*) FROM product_tags").fetchone()[0]
                source_count = conn.execute("SELECT COUNT(*) FROM product_sources").fetchone()[0]
                spec_count = conn.execute("SELECT COUNT(*) FROM product_specs").fetchone()[0]
            finally:
                conn.close()

            self.assertGreaterEqual(sales_count, 20)
            self.assertGreaterEqual(inventory_count, 20)
            self.assertGreaterEqual(review_count, 20)
            self.assertGreaterEqual(promotion_count, 10)
            self.assertGreaterEqual(tag_count, 40)
            self.assertGreaterEqual(source_count, 8)
            self.assertGreaterEqual(spec_count, 20)

    def test_real_product_sources_are_traceable(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)

            conn = sqlite3.connect(db_path)
            try:
                rows = conn.execute(
                    """
                    SELECT model_name, source_name, source_url, collected_at
                    FROM product_sources
                    WHERE source_type = 'official_spec'
                    """
                ).fetchall()
            finally:
                conn.close()

            self.assertGreaterEqual(len(rows), 8)
            self.assertTrue(all(row[2].startswith("https://") for row in rows))
            self.assertTrue(any("iPhone 15" in row[0] for row in rows))

    def test_student_budget_phone_recommendation_uses_scored_recommend(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("学生党预算有限，手机怎么选比较合适？")

            self.assertIsNone(result.error)
            self.assertEqual(result.parsed.query_type, "scored_recommend")
            self.assertEqual(result.parsed.table, "phone_info")
            self.assertIn("reviews", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            # verify scoring metadata was added
            self.assertIn("_score_total", result.rows[0])
            self.assertIn("学生党", result.answer)

    def test_high_rating_promotion_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("有哪些评分高而且正在促销的耳机？")

            self.assertIsNone(result.error)
            self.assertEqual(result.parsed.query_type, "promotion_recommend")
            self.assertEqual(result.parsed.table, "earphone_info")
            self.assertIn("promotions", result.sql)
            self.assertIn("reviews", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("促销", result.answer)

    def test_product_spec_query_uses_extended_specs_table(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("iPhone 15 的重量是多少？")

            self.assertIsNone(result.error)
            self.assertEqual(result.parsed.query_type, "spec_lookup")
            self.assertEqual(result.parsed.table, "phone_info")
            self.assertIn("product_specs", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("重量", result.answer)

    def test_benchmark_generator_marks_synthetic_data(self):
        from nl2sql.benchmark import generate_benchmark_rows

        rows = generate_benchmark_rows(per_category=3)

        self.assertEqual(len(rows), 9)
        self.assertTrue(all(row["data_note"] == "synthetic_benchmark_only" for row in rows))
        self.assertEqual({row["table_name"] for row in rows}, {"phone_info", "laptop_info", "earphone_info"})

    def test_recent_sales_rank_multitable_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("最近一个月销量最高的手机是哪款？")

            self.assertEqual(result.parsed.query_type, "recent_sales_rank")
            self.assertEqual(result.parsed.table, "phone_info")
            self.assertIn("sales_report", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("最近一个月销量最高", result.answer)

    def test_inventory_low_stock_multitable_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("哪些耳机库存低于 10 件？")

            self.assertEqual(result.parsed.query_type, "inventory_filter")
            self.assertEqual(result.parsed.table, "earphone_info")
            self.assertIn("inventory", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("库存低于", result.answer)

    def test_restock_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("哪些商品需要补货？")

            self.assertEqual(result.parsed.query_type, "restock_list")
            self.assertIn("inventory", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("需要补货", result.answer)

    def test_brand_total_sales_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("华为商品总销量是多少？")

            self.assertEqual(result.parsed.query_type, "brand_sales_sum")
            self.assertEqual(result.parsed.value, "华为")
            self.assertIn("sales_report", result.sql)
            self.assertGreaterEqual(result.rows[0]["total_sales"], 1)
            self.assertIn("华为", result.answer)

    def test_hot_low_stock_query(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("哪些手机销量高但库存不足？")

            self.assertEqual(result.parsed.query_type, "hot_low_stock")
            self.assertEqual(result.parsed.table, "phone_info")
            self.assertIn("sales_report", result.sql)
            self.assertIn("inventory", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("销量较高但库存不足", result.answer)

    def test_brand_short_question_runs_locally_without_llm(self):
        class ExplodingLLMClient:
            def generate_sql(self, question, conversation_history=None):
                raise AssertionError("品牌短问法不应该调用 DeepSeek")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path, llm_client=ExplodingLLMClient(), enable_llm=True)

            result = engine.ask("苹果")

            self.assertIsNone(result.error)
            self.assertEqual(result.source, "规则引擎")
            self.assertEqual(result.parsed.query_type, "brand_search")
            self.assertIn("UNION ALL", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("Apple", result.answer)

    def test_budget_long_battery_earphone_recommendation(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(db_path)

            result = engine.ask("我预算不高，想买续航好一点的耳机，有什么推荐？")

            self.assertIsNone(result.error)
            self.assertEqual(result.parsed.table, "earphone_info")
            self.assertEqual(result.parsed.query_type, "recommend")
            self.assertIn("battery_life", result.sql)
            self.assertIn("price", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("推荐", result.answer)

    def test_freeform_question_uses_deepseek_when_rules_are_not_enough(self):
        class FakeLLMClient:
            def generate_sql(self, question, conversation_history=None):
                return LLMQueryPlan(
                    sql=(
                        "SELECT model_name, brand, price, battery_life, stock "
                        "FROM earphone_info "
                        "WHERE stock > 0 AND price <= ? AND battery_life >= ? "
                        "ORDER BY price ASC, battery_life DESC LIMIT ?"
                    ),
                    params=(1000, 7, 5),
                    table="earphone_info",
                    query_type="ai_sql",
                    field="battery_life",
                )

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(
                db_path,
                llm_client=FakeLLMClient(),
                enable_llm=True,
                llm_polish=False,
                llm_strategy="fallback",
            )

            result = engine.ask("我想买通勤用、预算低一点、续航别太短的耳机")

            self.assertIsNone(result.error)
            self.assertEqual(result.source, "DeepSeek 智能模式")
            self.assertEqual(result.parsed.table, "earphone_info")
            self.assertEqual(result.parsed.query_type, "ai_sql")
            self.assertIn("battery_life", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("智能模式查询到", result.answer)

    def test_deepseek_priority_reports_failure_when_no_local_rule_can_answer(self):
        class TimeoutLLMClient:
            def generate_sql(self, question, conversation_history=None):
                raise RuntimeError("read operation timed out")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(
                db_path,
                llm_client=TimeoutLLMClient(),
                enable_llm=True,
                llm_polish=False,
                llm_strategy="always",
            )

            result = engine.ask("这些商品的售后政策和保修条款怎么样")

            self.assertIsNotNone(result.error)
            self.assertIn("DeepSeek 优先模式调用失败", result.error)
            self.assertIn("本地规则无法覆盖", result.error)
            self.assertEqual(result.source, "DeepSeek 优先模式（调用失败）")

    def test_deepseek_timeout_uses_semantic_fallback_for_freeform_earphone_request(self):
        class TimeoutLLMClient:
            def generate_sql(self, question, conversation_history=None):
                raise RuntimeError("read operation timed out")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            engine = ProductQAEngine(
                db_path,
                llm_client=TimeoutLLMClient(),
                enable_llm=True,
                llm_polish=False,
                llm_strategy="always",
            )

            result = engine.ask("我不太懂参数，就想买个便宜耐用的耳机。")

            self.assertIsNone(result.error)
            self.assertEqual(result.parsed.table, "earphone_info")
            self.assertEqual(result.parsed.query_type, "semantic_recommend")
            self.assertIn("price <=", result.sql)
            self.assertIn("battery_life", result.sql)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("语义兜底", result.source)
            self.assertIn("推荐", result.answer)

    def test_deepseek_prompt_teaches_freeform_recommendation_intent(self):
        prompt = DeepSeekClient._sql_system_prompt()

        self.assertIn("预算不高", prompt)
        self.assertIn("续航好", prompt)
        self.assertIn("推荐", prompt)
        self.assertIn("ORDER BY price ASC", prompt)
        self.assertIn("product_tags", prompt)
        self.assertIn("reviews", prompt)
        self.assertIn("promotions", prompt)
        self.assertIn("product_sources", prompt)
        self.assertIn("真实公开来源", prompt)

    def test_conversation_turn_summary_uses_its_table(self):
        turn = ConversationTurn(
            question="iPhone 15 的价格是多少？",
            table="phone_info",
            query_type="price",
            field="price",
            product_name="iPhone 15",
        )

        summary = turn.summary

        self.assertIn("phone_info", summary)
        self.assertIn("iPhone 15", summary)
        self.assertIn("price", summary)

    def test_context_followup_resolves_product_reference(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            history = ConversationHistory()
            engine = ProductQAEngine(db_path)

            first = engine.ask_with_context("iPhone 15 的价格是多少？", history)
            followup = engine.ask_with_context("它的重量是多少？", history)

            self.assertIsNone(first.error)
            self.assertIsNone(followup.error)
            self.assertEqual(followup.parsed.query_type, "spec_lookup")
            self.assertEqual(followup.parsed.product_name, "iPhone 15")
            self.assertIn("product_specs", followup.sql)
            self.assertIn("重量", followup.answer)

    def test_explain_sql_describes_filter_and_order(self):
        steps = explain_sql(
            "SELECT model_name, brand, price FROM phone_info "
            "WHERE price <= ? ORDER BY price ASC LIMIT ?",
            params=(3000, 5),
        )

        joined = "\n".join(steps)
        self.assertIn("phone_info", joined)
        self.assertIn("筛选", joined)
        self.assertIn("排序", joined)
        self.assertIn("返回前", joined)


if __name__ == "__main__":
    unittest.main()
