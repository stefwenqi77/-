from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Generator

from .schema import SCHEMA_MAP


DEEPSEEK_BASE_URL = "https://api.deepseek.com"


@dataclass(frozen=True)
class LLMQueryPlan:
    sql: str
    params: tuple[Any, ...] = ()
    table: str = "phone_info"
    query_type: str = "ai_sql"
    field: str | None = None


class DeepSeekClient:
    def __init__(
        self,
        api_key: str,
        model: str = "deepseek-v4-flash",
        base_url: str = DEEPSEEK_BASE_URL,
        timeout: int = 15,
    ):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def generate_sql(
        self, question: str, conversation_history: object | None = None
    ) -> LLMQueryPlan:
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._sql_system_prompt(conversation_history)},
                {"role": "user", "content": question},
            ],
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "max_tokens": 700,
        }
        data = self._post_json("/chat/completions", payload)
        content = data["choices"][0]["message"]["content"]
        content = content.strip().removeprefix("```json").removesuffix("```").strip()
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                f"DeepSeek 返回了无法解析的 JSON：{content[:200]}"
            ) from exc
        return LLMQueryPlan(
            sql=parsed["sql"],
            params=tuple(parsed.get("params", [])),
            table=parsed.get("table", "phone_info"),
            query_type=parsed.get("query_type", "ai_sql"),
            field=parsed.get("field"),
        )

    def polish_answer(
        self,
        question: str,
        sql: str,
        rows: list[dict],
        conversation_history: object | None = None,
    ) -> str:
        compact_rows = rows[:20]
        context = {
            "question": question,
            "sql": sql,
            "rows": compact_rows,
            "row_count": len(rows),
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._polish_system_prompt(conversation_history)},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
            "temperature": 0.5,
            "max_tokens": 600,
        }
        data = self._post_json("/chat/completions", payload)
        return data["choices"][0]["message"]["content"].strip()

    def polish_answer_stream(
        self,
        question: str,
        sql: str,
        rows: list[dict],
        conversation_history: object | None = None,
    ) -> Generator[str, None, None]:
        """Stream the polished answer token by token."""
        compact_rows = rows[:20]
        context = {
            "question": question,
            "sql": sql,
            "rows": compact_rows,
            "row_count": len(rows),
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": self._polish_system_prompt(conversation_history)},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
            "temperature": 0.5,
            "max_tokens": 600,
            "stream": True,
        }
        yield from self._post_json_stream("/chat/completions", payload)

    @staticmethod
    def _polish_system_prompt(conversation_history: object | None = None) -> str:
        base = """你是一个专业、热情的商品导购客服，你的回答会直接展示给用户。

## 核心原则
- 像真人导购一样说话，温暖、自然、有帮助感，不要像机器人在报数据
- 先理解用户真正想要什么（想买？在比价？随便看看？查库存？），再针对性回复
- 只基于查询结果中的数据回答，绝不编造价格、参数、库存
- 回答长度控制在 2-5 句，信息量大但读起来不累

## 不同场景的回复风格
- 用户想买某类商品：先推荐最合适的 1-2 款，说明理由（价格、性能、口碑），再提其他选择
- 用户查询具体商品：直接给出关键信息，加一句实用建议（比如库存紧张提醒、性价比评价）
- 用户做对比/筛选：帮用户总结差异，给出选购建议
- 用户查库存/销量：先给结论，再列数据
- 用户问品牌/系列：理解用户可能在找某个系列（如 Pro、Air、Mate），主动帮用户筛选和归类
- 用户追问/补充筛选：结合对话历史，在已有结果基础上进一步帮助用户

## 格式要求
- 用自然段落，不要用列表符号或表格
- 适当使用「您」称呼用户
- 价格用「元」为单位，保留原始数字
- 如果结果较多（超过 5 条），挑最有代表性的介绍，最后说「共查到 X 款，需要帮您进一步筛选吗？」
- 如果只有 1 条结果，直接给出详情
- 如果结果为空，真诚告知并给出替代建议（比如放宽条件、换个品类）"""
        if conversation_history and getattr(conversation_history, "__bool__", lambda: False)():
            ctx = conversation_history.to_llm_context() if hasattr(conversation_history, "to_llm_context") else ""
            if ctx:
                return ctx + "\n\n" + base
        return base

    def _post_json(self, path: str, payload: dict) -> dict:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"DeepSeek API 调用失败：{exc}") from exc

    def _post_json_stream(
        self, path: str, payload: dict
    ) -> Generator[str, None, None]:
        """Post to DeepSeek API with stream=True, yield content deltas."""
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            f"{self.base_url}{path}",
            data=body,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                for raw_line in response:
                    line = raw_line.decode("utf-8").strip()
                    if not line or not line.startswith("data: "):
                        continue
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break
                    try:
                        data = json.loads(data_str)
                        choices = data.get("choices", [])
                        if choices:
                            delta = choices[0].get("delta", {})
                            content = delta.get("content", "")
                            if content:
                                yield content
                    except (json.JSONDecodeError, KeyError, IndexError):
                        continue
        except urllib.error.URLError as exc:
            raise RuntimeError(f"DeepSeek API 流式调用失败：{exc}") from exc

    @staticmethod
    def _sql_system_prompt(conversation_history: object | None = None) -> str:
        schema_lines = []
        for table_name, info in SCHEMA_MAP.items():
            schema_lines.append(f"- {table_name}({', '.join(info.fields)})")
        schema_lines.extend(
            [
                "- sales_report(product_table, model_name, month, sales_volume, sales_amount)",
                "- inventory(product_table, model_name, warehouse, stock, restock_status)",
                "- reviews(product_table, model_name, rating, review_count, positive_rate, data_note)",
                "- promotions(product_table, model_name, promo_price, discount_label, start_date, end_date, data_note)",
                "- product_tags(product_table, model_name, tag, tag_source)",
                "- product_sources(product_table, model_name, source_name, source_url, source_type, collected_at)",
                "- product_specs(product_table, model_name, release_date, color_options, weight, screen_size, warranty, connectivity, spec_note)",
            ]
        )
        examples = [
            {
                "question": "我预算不高，想买续航好一点的耳机，有什么推荐？",
                "json": {
                    "sql": (
                        "SELECT model_name, brand, price, battery_life, noise_cancelling, stock "
                        "FROM earphone_info WHERE stock > 0 AND price <= ? AND battery_life >= ? "
                        "ORDER BY price ASC, battery_life DESC LIMIT ?"
                    ),
                    "params": [1000, 7, 5],
                    "table": "earphone_info",
                    "query_type": "ai_sql",
                    "field": "battery_life",
                },
            },
            {
                "question": "三千以内电池大一点的手机帮我看看",
                "json": {
                    "sql": (
                        "SELECT model_name, brand, price, battery_capacity, stock "
                        "FROM phone_info WHERE stock > 0 AND price <= ? AND battery_capacity >= ? "
                        "ORDER BY price ASC, battery_capacity DESC LIMIT ?"
                    ),
                    "params": [3000, 5000, 5],
                    "table": "phone_info",
                    "query_type": "ai_sql",
                    "field": "battery_capacity",
                },
            },
            {
                "question": "最近哪个手机卖得最好但是库存偏低？",
                "json": {
                    "sql": (
                        "SELECT p.model_name, p.brand, s.sales_volume, i.stock, i.restock_status "
                        "FROM sales_report s "
                        "JOIN inventory i ON i.product_table = s.product_table AND i.model_name = s.model_name "
                        "JOIN phone_info p ON p.model_name = s.model_name "
                        "WHERE s.product_table = ? AND s.month = (SELECT MAX(month) FROM sales_report WHERE product_table = ?) "
                        "AND i.stock < ? ORDER BY s.sales_volume DESC, i.stock ASC LIMIT ?"
                    ),
                    "params": ["phone_info", "phone_info", 10, 5],
                    "table": "phone_info",
                    "query_type": "ai_sql",
                    "field": "sales",
                },
            },
            {
                "question": "学生党预算有限，手机怎么选比较合适？",
                "json": {
                    "sql": (
                        "SELECT p.model_name, p.brand, p.price, p.stock, r.rating, r.review_count, t.tag "
                        "FROM product_tags t JOIN phone_info p ON p.model_name = t.model_name "
                        "LEFT JOIN reviews r ON r.product_table = t.product_table AND r.model_name = t.model_name "
                        "WHERE t.product_table = ? AND t.tag = ? AND p.stock > 0 "
                        "ORDER BY p.price ASC, COALESCE(r.rating, 0) DESC, p.sales DESC LIMIT ?"
                    ),
                    "params": ["phone_info", "学生党", 5],
                    "table": "phone_info",
                    "query_type": "ai_sql",
                    "field": "tag",
                },
            },
            {
                "question": "有哪些评分高而且正在促销的耳机？",
                "json": {
                    "sql": (
                        "SELECT p.model_name, p.brand, p.price, pr.promo_price, pr.discount_label, r.rating, r.review_count "
                        "FROM promotions pr JOIN earphone_info p ON p.model_name = pr.model_name "
                        "LEFT JOIN reviews r ON r.product_table = pr.product_table AND r.model_name = pr.model_name "
                        "WHERE pr.product_table = ? AND COALESCE(r.rating, 0) >= ? AND p.stock > 0 "
                        "ORDER BY pr.promo_price ASC, r.rating DESC LIMIT ?"
                    ),
                    "params": ["earphone_info", 4.5, 5],
                    "table": "earphone_info",
                    "query_type": "ai_sql",
                    "field": "rating",
                },
            },
            {
                "question": "之前查了手机，那华为的呢？",
                "json": {
                    "sql": (
                        "SELECT '手机' AS category, model_name, brand, price, stock "
                        "FROM phone_info WHERE brand = ? "
                        "UNION ALL "
                        "SELECT '笔记本' AS category, model_name, brand, price, stock "
                        "FROM laptop_info WHERE brand = ? "
                        "UNION ALL "
                        "SELECT '耳机' AS category, model_name, brand, price, stock "
                        "FROM earphone_info WHERE brand = ? "
                        "ORDER BY category, price ASC"
                    ),
                    "params": ["华为", "华为", "华为"],
                    "table": "all_products",
                    "query_type": "ai_sql",
                    "field": "brand",
                },
            },
        ]
        base = (
            "你是一个严格的 NL2SQL 解析器，只能返回 JSON。"
            "只能生成 SQLite SELECT 查询，禁止 INSERT、UPDATE、DELETE、DROP、ALTER、CREATE、PRAGMA、分号和多语句。"
            "需要使用参数占位符 ?，把参数放进 params 数组。"
            "如果问题需要销量或库存业务表，可以 JOIN sales_report 或 inventory。"
            "如果问题涉及学生党、通勤、办公、性价比等用途标签，可以 JOIN product_tags。"
            "如果问题涉及评分、评价、口碑，可以 JOIN reviews；涉及促销、优惠、折扣，可以 JOIN promotions。"
            "product_sources 用于展示真实公开来源，只在用户询问数据来源时查询；"
            "product_sources.source_type='official_spec' 表示真实公开来源，reviews/promotions/tags 是课程业务演示或衍生字段。"
            "字段含义：price 是价格，stock 是库存，sales 是销量，battery_capacity 是手机电池容量，"
            "battery_life 是耳机单次续航小时数，noise_cancelling 是是否支持降噪。"
            "口语化意图映射：预算不高、不太贵、便宜、性价比，通常转成 price 上限；"
            "手机预算不高可用 price <= 3000，耳机预算不高可用 price <= 1000，笔记本预算不高可用 price <= 6000。"
            "续航好、续航长、续航久：耳机用 battery_life >= 7，手机用 battery_capacity >= 5000。"
            "推荐、帮我看看、有什么适合：选择 model_name、brand、price 和相关属性，要求 stock > 0，"
            "并使用 ORDER BY price ASC 或相关指标 DESC，再 LIMIT 5。"
            "JSON 格式必须为："
            '{"sql":"SELECT ... WHERE field = ?","params":[],"table":"phone_info","query_type":"ai_sql","field":"price"}'
            "。数据库结构：\n"
            + "\n".join(schema_lines)
            + "\n示例：\n"
            + json.dumps(examples, ensure_ascii=False)
        )
        if conversation_history and getattr(conversation_history, "__bool__", lambda: False)():
            ctx = conversation_history.to_llm_context() if hasattr(conversation_history, "to_llm_context") else ""
            if ctx:
                return ctx + "\n\n" + base
        return base


def generic_llm_answer(rows: list[dict]) -> str:
    if not rows:
        return "智能模式没有查询到符合条件的商品。"
    names = [str(row.get("model_name") or row.get("brand") or row) for row in rows[:8]]
    return f"智能模式查询到 {len(rows)} 条结果，主要包括：" + "、".join(names) + "。"
