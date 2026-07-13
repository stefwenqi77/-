import tempfile
import unittest
from dataclasses import dataclass
from pathlib import Path

from nl2sql.database import initialize_database
from nl2sql.engine import ProductQAEngine


@dataclass
class FakePlan:
    sql: str
    params: tuple = ()
    table: str = "phone_info"
    query_type: str = "ai_sql"
    field: str | None = None


class FakeLLMClient:
    def __init__(self, plan: FakePlan, answer: str = "智能模式回答"):
        self.plan = plan
        self.answer = answer
        self.generated_questions = []
        self.polished_rows = []

    def generate_sql(self, question, conversation_history=None):
        self.generated_questions.append(question)
        return self.plan

    def polish_answer(self, question, sql, rows, conversation_history=None):
        self.polished_rows.append(rows)
        return self.answer

    def polish_answer_stream(self, question, sql, rows, conversation_history=None):
        self.polished_rows.append(rows)
        for char in self.answer:
            yield char


class LLMIntegrationTests(unittest.TestCase):
    def test_hybrid_engine_uses_llm_for_freeform_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            fake_client = FakeLLMClient(
                FakePlan(
                    sql="SELECT model_name, price, battery_capacity FROM phone_info WHERE price <= ? AND battery_capacity >= ? ORDER BY price ASC LIMIT 5",
                    params=(3000, 5000),
                    table="phone_info",
                    query_type="ai_sql",
                    field="price",
                ),
                answer="预算 3000 元以内且电池较大的手机已筛选出来。",
            )
            engine = ProductQAEngine(db_path, llm_client=fake_client, enable_llm=True)

            result = engine.ask("我预算三千以内，想要电池大一点的手机，帮我看看有哪些？")

            self.assertIsNone(result.error)
            self.assertEqual(result.source, "DeepSeek 智能模式")
            self.assertEqual(fake_client.generated_questions[-1], result.question)
            self.assertGreaterEqual(len(result.rows), 1)
            self.assertIn("预算 3000 元以内", result.answer)
            self.assertEqual(len(fake_client.polished_rows), 1)

    def test_fast_llm_mode_does_not_call_answer_polish(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            fake_client = FakeLLMClient(
                FakePlan(
                    sql="SELECT model_name, price FROM phone_info WHERE price <= ? ORDER BY price ASC LIMIT 3",
                    params=(3000,),
                    table="phone_info",
                    query_type="ai_sql",
                    field="price",
                )
            )
            engine = ProductQAEngine(db_path, llm_client=fake_client, enable_llm=True, llm_polish=False)

            result = engine.ask("预算三千以内的手机")

            self.assertIsNone(result.error)
            self.assertEqual(result.source, "DeepSeek 智能模式")
            self.assertEqual(len(fake_client.generated_questions), 1)
            self.assertEqual(len(fake_client.polished_rows), 0)
            self.assertIn("智能模式查询到", result.answer)

    def test_deepseek_first_strategy_uses_llm_even_when_rule_can_answer(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            fake_client = FakeLLMClient(
                FakePlan(
                    sql="SELECT model_name, price FROM phone_info WHERE brand = ? ORDER BY price ASC LIMIT 5",
                    params=("Apple",),
                    table="phone_info",
                    query_type="ai_sql",
                    field="brand",
                )
            )
            engine = ProductQAEngine(
                db_path,
                llm_client=fake_client,
                enable_llm=True,
                llm_polish=False,
                llm_strategy="always",
            )

            result = engine.ask("苹果")

            self.assertIsNone(result.error)
            self.assertEqual(result.source, "DeepSeek 优先模式")
            self.assertEqual(len(fake_client.generated_questions), 1)
            self.assertEqual(result.parsed.query_type, "ai_sql")
            self.assertGreaterEqual(len(result.rows), 1)

    def test_hybrid_engine_rejects_unsafe_llm_sql(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            fake_client = FakeLLMClient(FakePlan(sql="DELETE FROM phone_info", table="phone_info"))
            engine = ProductQAEngine(db_path, llm_client=fake_client, enable_llm=True)

            result = engine.ask("把手机数据清空")

            self.assertIsNotNone(result.error)
            self.assertIn("SQL 安全校验失败", result.error)
            self.assertEqual(result.source, "DeepSeek 智能模式")

    def test_llm_answer_polish_failure_falls_back_to_fast_local_summary(self):
        class SlowPolishClient(FakeLLMClient):
            def polish_answer(self, question, sql, rows, conversation_history=None):
                self.polished_rows.append(rows)
                raise RuntimeError("answer polish timed out")

        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "products.db"
            initialize_database(db_path)
            fake_client = SlowPolishClient(
                FakePlan(
                    sql="SELECT model_name, price FROM phone_info WHERE price <= ? ORDER BY price ASC LIMIT 3",
                    params=(3000,),
                    table="phone_info",
                    query_type="ai_sql",
                    field="price",
                )
            )
            engine = ProductQAEngine(db_path, llm_client=fake_client, enable_llm=True, llm_polish=True)

            result = engine.ask("预算三千以内的手机")

            self.assertIsNone(result.error)
            self.assertEqual(len(fake_client.polished_rows), 1)
            self.assertIn("智能模式查询到", result.answer)


if __name__ == "__main__":
    unittest.main()
