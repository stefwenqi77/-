from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any, Generator

from .answer import rows_to_answer
from .conversation import ConversationHistory, ConversationTurn
from .database import query_database
from .llm import LLMQueryPlan, generic_llm_answer
from .parser import ParsedQuestion, parse_question
from .recommend import SCENE_LABELS, explain_recommendation, score_and_rank
from .schema import QUERY_TEMPLATES, SCHEMA_MAP
from .validator import is_safe_select


@dataclass
class QueryResult:
    question: str
    parsed: ParsedQuestion
    sql: str
    params: tuple[Any, ...] = ()
    rows: list[dict] = field(default_factory=list)
    answer: str = ""
    from_cache: bool = False
    error: str | None = None
    source: str = "规则引擎"
    timings: dict[str, int] = field(default_factory=dict)
    elapsed_ms: int = 0
    image_url: str | None = None
    chip: str | None = None
    extended_specs: dict | None = None


class ProductQAEngine:
    def __init__(
        self,
        db_path: str | Path | None = None,
        llm_client: object | None = None,
        enable_llm: bool = False,
        llm_polish: bool = True,
        llm_strategy: str = "fallback",
    ):
        self.db_path = Path(db_path) if db_path else None
        self.llm_client = llm_client
        self.enable_llm = enable_llm
        self.llm_polish = llm_polish
        self.llm_strategy = llm_strategy
        self.query_cache: OrderedDict[str, QueryResult] = OrderedDict()
        self._cache_maxsize: int = 256

    def generate(self, question: str) -> QueryResult:
        parsed = parse_question(question)
        sql, params = self._build_sql(parsed)
        return QueryResult(question=question, parsed=parsed, sql=sql, params=params)

    def ask(self, question: str) -> QueryResult:
        return self.ask_with_context(question, history=None)

    def ask_with_context(
        self, question: str, history: ConversationHistory | None = None
    ) -> QueryResult:
        """Ask a question with conversation context."""
        context = history if history and history.turns else None
        parsed_for_cache = parse_question(question, context)
        # 缓存键包含 query_type, 避免追问/非追问同名问题互相覆盖
        cache_key = f"{parsed_for_cache.normalized}|{parsed_for_cache.query_type}"

        # 追问结果不缓存: 同一追问文字可能对应不同的累积条件
        if parsed_for_cache.query_type == "follow_up":
            pass  # 跳过缓存检查,直接执行
        elif cache_key in self.query_cache:
            cached = self.query_cache[cache_key]
            result = QueryResult(
                question=question,  # 使用当前问题文本而非缓存中的旧问题
                parsed=cached.parsed,
                sql=cached.sql,
                params=cached.params,
                rows=cached.rows,
                answer=cached.answer,
                from_cache=True,
                error=cached.error,
                source=cached.source,
                timings={"cache": 1, "total": 1},
                image_url=cached.image_url,
                chip=cached.chip,
                extended_specs=cached.extended_specs,
            )
            self._record_turn(history, result)
            return result

        total_start = perf_counter()
        build_start = perf_counter()
        result = self.generate_with_context(question, history)
        result.timings["parse_and_sql"] = _elapsed_ms(build_start)
        if self._should_use_llm(result):
            llm_start = perf_counter()
            saved_timings = result.timings.copy()
            result = self._generate_with_llm(question, history)
            result.timings.update(saved_timings)
            result.timings["llm_sql"] = _elapsed_ms(llm_start)

        if result.error:
            result.timings["total"] = _elapsed_ms(total_start)
            return result
        if not self.db_path:
            result.error = "数据库路径未配置。"
            result.timings["total"] = _elapsed_ms(total_start)
            return result
        if not is_safe_select(result.sql):
            result.error = "SQL 安全校验失败，只允许执行 SELECT 查询。"
            result.timings["total"] = _elapsed_ms(total_start)
            return result

        db_start = perf_counter()
        result.rows = query_database(self.db_path, result.sql, result.params)
        result.timings["database"] = _elapsed_ms(db_start)
        self._enrich_single_product(result)
        if result.parsed.query_type == "scored_recommend":
            result = self._score_and_rank(result)
        answer_start = perf_counter()
        llm_source = self._llm_source
        if self.llm_polish and self.llm_client and result.rows and hasattr(self.llm_client, "polish_answer"):
            result.answer = self._polish_llm_answer(question, result, history)
        elif result.source == llm_source:
            result.answer = generic_llm_answer(result.rows)
        else:
            result.answer = rows_to_answer(result.parsed, result.rows)
        result.timings["answer"] = _elapsed_ms(answer_start)
        result.timings["total"] = _elapsed_ms(total_start)

        self._cache_put(cache_key, result)
        self._record_turn(history, result)
        return result

    def ask_stream(
        self,
        question: str,
        history: ConversationHistory | None = None,
    ) -> Generator[dict, None, None]:
        """Ask a question and stream the response events.

        Yields dicts with keys: stage, message, delta, sql, parsed, rows, result.
        """
        context = history if history and history.turns else None

        yield {"stage": "parsing", "message": "正在识别问题意图…"}
        parsed = parse_question(question, context)

        yield {"stage": "parsed", "message": f"识别意图: {parsed.query_type}", "parsed": parsed}

        yield {"stage": "sql_generating", "message": "正在生成 SQL…"}
        result = self.generate_with_context(question, history)

        if self._should_use_llm(result):
            yield {"stage": "llm_calling", "message": "正在调用 DeepSeek 智能解析…"}
            result = self._generate_with_llm(question, history)

        yield {"stage": "sql_generated", "message": "SQL 已生成", "sql": result.sql, "parsed": result.parsed}

        if result.error:
            yield {"stage": "error", "message": result.error, "result": result}
            return
        if not self.db_path:
            result.error = "数据库路径未配置。"
            yield {"stage": "error", "message": result.error, "result": result}
            return
        if not is_safe_select(result.sql):
            result.error = "SQL 安全校验失败，只允许执行 SELECT 查询。"
            yield {"stage": "error", "message": result.error, "result": result}
            return

        yield {"stage": "executing", "message": "正在执行数据库查询…"}
        result.rows = query_database(self.db_path, result.sql, result.params)
        self._enrich_single_product(result)

        if result.parsed.query_type == "scored_recommend":
            yield {"stage": "scoring", "message": "正在根据场景智能排序…"}
            result = self._score_and_rank(result)

        yield {
            "stage": "executed",
            "message": f"查询到 {len(result.rows)} 条结果",
            "rows": result.rows,
            "row_count": len(result.rows),
        }

        if self.llm_polish and self.llm_client and result.rows and hasattr(self.llm_client, "polish_answer_stream"):
            yield {"stage": "streaming", "message": "正在组织回答…"}
            full_answer = ""
            try:
                for delta in self.llm_client.polish_answer_stream(
                    question, result.sql, result.rows, history
                ):
                    full_answer += delta
                    yield {"stage": "streaming", "delta": delta}
            except Exception:
                full_answer = generic_llm_answer(result.rows)
            result.answer = full_answer
        elif result.source == self._llm_source:
            result.answer = generic_llm_answer(result.rows)
            yield {"stage": "streaming", "delta": result.answer}
        else:
            result.answer = rows_to_answer(result.parsed, result.rows)
            yield {"stage": "streaming", "delta": result.answer}

        parsed_for_cache = parse_question(question, context)
        cache_key = f"{parsed_for_cache.normalized}|{parsed_for_cache.query_type}"
        self._cache_put(cache_key, result)
        self._record_turn(history, result)
        yield {"stage": "done", "message": "查询完成", "result": result}

    def generate_with_context(
        self, question: str, history: ConversationHistory | None = None
    ) -> QueryResult:
        """Generate SQL with context-aware parsing."""
        context = history if history and history.turns else None
        parsed = parse_question(question, context)
        sql, params = self._build_sql(parsed)
        return QueryResult(question=question, parsed=parsed, sql=sql, params=params)

    def _cache_put(self, key: str, result: QueryResult) -> None:
        if key in self.query_cache:
            self.query_cache.move_to_end(key)
            self.query_cache[key] = result
            return
        while len(self.query_cache) >= self._cache_maxsize:
            self.query_cache.popitem(last=False)
        self.query_cache[key] = result

    @staticmethod
    def _record_turn(
        history: ConversationHistory | None, result: QueryResult
    ) -> None:
        if history is None:
            return
        # 提取 result_models 和 active_conditions 以支持后续缩窄追问
        result_models = None
        active_conditions = None
        if result.rows:
            result_models = [row.get("model_name", "") for row in result.rows if row.get("model_name")]
        if result.parsed.value and isinstance(result.parsed.value, list):
            active_conditions = result.parsed.value
        history.add(
            ConversationTurn(
                question=result.question,
                table=result.parsed.table,
                query_type=result.parsed.query_type,
                field=result.parsed.field,
                product_name=result.parsed.product_name,
                brand=result.parsed.value if result.parsed.query_type in ("brand_search", "brand_sales_sum") else None,
                operator=result.parsed.operator,
                value=result.parsed.value,
                sql=result.sql,
                answer=result.answer,
                result_models=result_models,
                active_conditions=active_conditions,
            )
        )

    def _should_use_llm(self, result: QueryResult) -> bool:
        if not self.enable_llm or not self.llm_client:
            return False
        if self.llm_strategy == "always":
            return True
        if result.parsed.query_type == "unsupported":
            return True
        if result.parsed.query_type in ("price", "stock") and not result.parsed.product_name:
            return True
        return False

    @property
    def _llm_source(self) -> str:
        return "DeepSeek 优先模式" if self.llm_strategy == "always" else "DeepSeek 智能模式"

    def _generate_with_llm(
        self, question: str, history: ConversationHistory | None = None
    ) -> QueryResult:
        try:
            plan = self.llm_client.generate_sql(question, history)
        except Exception as exc:
            if self.llm_strategy == "always":
                return self._fallback_result(question, exc)
            parsed = parse_question(question, context=history)
            return QueryResult(
                question=question,
                parsed=parsed,
                sql="SELECT model_name FROM phone_info WHERE 1 = 0",
                error=f"DeepSeek 智能模式调用失败：{exc}",
                source=self._llm_source,
            )

        if not isinstance(plan, LLMQueryPlan):
            plan = LLMQueryPlan(
                sql=plan.sql,
                params=tuple(getattr(plan, "params", ())),
                table=getattr(plan, "table", "phone_info"),
                query_type=getattr(plan, "query_type", "ai_sql"),
                field=getattr(plan, "field", None),
            )
        parsed = ParsedQuestion(
            original=question,
            normalized=parse_question(question).normalized,
            table=plan.table,
            query_type=plan.query_type,
            field=plan.field,
        )
        return QueryResult(
            question=question,
            parsed=parsed,
            sql=plan.sql,
            params=plan.params,
            source=self._llm_source,
        )

    def _fallback_result(self, question: str, exc: Exception) -> QueryResult:
        result = self.generate(question)
        if self._local_rule_cannot_answer(result):
            semantic_result = self._semantic_fallback_result(question, exc)
            if semantic_result:
                return semantic_result
            result.error = f"DeepSeek 优先模式调用失败，且本地规则无法覆盖这个自由问法：{exc}"
            result.source = "DeepSeek 优先模式（调用失败）"
            return result
        result.source = "规则引擎（DeepSeek 调用失败回退）"
        return result

    @staticmethod
    def _local_rule_cannot_answer(result: QueryResult) -> bool:
        if result.parsed.query_type == "unsupported":
            return True
        if result.parsed.query_type in ("price", "stock") and not result.parsed.product_name:
            return True
        return "WHERE 1 = 0" in result.sql

    def _semantic_fallback_result(self, question: str, exc: Exception) -> QueryResult | None:
        parsed = parse_question(question)
        normalized = parsed.normalized
        wants_recommendation = any(
            word in normalized
            for word in (
                "买",
                "推荐",
                "适合",
                "帮我看看",
                "帮我找",
                "有什么",
                "怎么选",
                "挑",
            )
        )
        budget_sensitive = any(
            word in normalized
            for word in ("预算不高", "预算有限", "不太贵", "便宜", "性价比", "学生党", "价格低", "预算低")
        )
        durable_or_battery = any(word in normalized for word in ("耐用", "续航", "电池", "用得久", "持久"))
        if not wants_recommendation:
            return None

        if parsed.table == "earphone_info":
            max_price = 1000 if budget_sensitive else None
            min_battery_life = 7 if durable_or_battery else None
            where_parts = ["stock > 0"]
            params: list[Any] = []
            if max_price is not None:
                where_parts.append("price <= ?")
                params.append(max_price)
            if min_battery_life is not None:
                where_parts.append("battery_life >= ?")
                params.append(min_battery_life)
            if len(where_parts) == 1:
                where_parts.append("price <= ?")
                params.append(1500)
            params.append(5)
            fallback_parsed = ParsedQuestion(
                original=question,
                normalized=normalized,
                table="earphone_info",
                query_type="semantic_recommend",
                field="battery_life" if durable_or_battery else "price",
                operator="semantic_fallback",
                value={"max_price": max_price, "min_battery_life": min_battery_life},
                limit=5,
            )
            return QueryResult(
                question=question,
                parsed=fallback_parsed,
                sql=f"""
                SELECT model_name, brand, price, battery_life, noise_cancelling, stock
                FROM earphone_info
                WHERE {' AND '.join(where_parts)}
                ORDER BY price ASC, battery_life DESC
                LIMIT ?
                """.strip(),
                params=tuple(params),
                source=f"语义兜底（DeepSeek 调用失败：{exc}）",
            )

        if parsed.table == "phone_info":
            max_price = 3000 if budget_sensitive else None
            min_battery = 5000 if durable_or_battery else None
            where_parts = ["stock > 0"]
            params = []
            if max_price is not None:
                where_parts.append("price <= ?")
                params.append(max_price)
            if min_battery is not None:
                where_parts.append("battery_capacity >= ?")
                params.append(min_battery)
            if len(where_parts) == 1:
                where_parts.append("price <= ?")
                params.append(5000)
            params.append(5)
            fallback_parsed = ParsedQuestion(
                original=question,
                normalized=normalized,
                table="phone_info",
                query_type="semantic_recommend",
                field="battery_capacity" if durable_or_battery else "price",
                operator="semantic_fallback",
                value={"max_price": max_price, "min_battery_capacity": min_battery},
                limit=5,
            )
            return QueryResult(
                question=question,
                parsed=fallback_parsed,
                sql=f"""
                SELECT model_name, brand, price, battery_capacity, storage, stock
                FROM phone_info
                WHERE {' AND '.join(where_parts)}
                ORDER BY price ASC, battery_capacity DESC
                LIMIT ?
                """.strip(),
                params=tuple(params),
                source=f"语义兜底（DeepSeek 调用失败：{exc}）",
            )

        if parsed.table == "laptop_info":
            max_price = 6000 if budget_sensitive else 8000
            fallback_parsed = ParsedQuestion(
                original=question,
                normalized=normalized,
                table="laptop_info",
                query_type="semantic_recommend",
                field="price",
                operator="semantic_fallback",
                value={"max_price": max_price},
                limit=5,
            )
            return QueryResult(
                question=question,
                parsed=fallback_parsed,
                sql="""
                SELECT model_name, brand, price, cpu, memory, stock
                FROM laptop_info
                WHERE stock > 0 AND price <= ?
                ORDER BY price ASC, sales DESC
                LIMIT ?
                """.strip(),
                params=(max_price, 5),
                source=f"语义兜底（DeepSeek 调用失败：{exc}）",
            )

        return None

    def _polish_llm_answer(
        self,
        question: str,
        result: QueryResult,
        history: ConversationHistory | None = None,
    ) -> str:
        if not self.llm_client or not hasattr(self.llm_client, "polish_answer"):
            return generic_llm_answer(result.rows)
        try:
            return self.llm_client.polish_answer(question, result.sql, result.rows, history)
        except Exception:
            return generic_llm_answer(result.rows)

    def _enrich_single_product(self, result: QueryResult) -> None:
        """Fetch image_url, chip, and extended specs for single-product results."""
        if not result.rows or len(result.rows) != 1:
            return
        if not result.parsed.product_name:
            return
        if not self.db_path:
            return

        table = result.parsed.table
        model_name = result.rows[0].get("model_name", "")
        if not model_name:
            return

        spec_rows = query_database(
            self.db_path,
            """
            SELECT image_url, release_date, color_options, weight,
                   screen_size, warranty, connectivity, spec_note
            FROM product_specs
            WHERE product_table = ? AND model_name = ?
            LIMIT 1
            """,
            (table, model_name),
        )
        if spec_rows:
            result.image_url = spec_rows[0].get("image_url") or None
            rest = dict(spec_rows[0])
            rest.pop("image_url", None)
            result.extended_specs = rest if any(v for v in rest.values()) else None

        if table == "phone_info":
            chip_rows = query_database(
                self.db_path,
                "SELECT chip FROM phone_info WHERE model_name = ? LIMIT 1",
                (model_name,),
            )
            if chip_rows and chip_rows[0].get("chip"):
                result.chip = chip_rows[0]["chip"]

    def _build_scored_recommend_sql(self, parsed: ParsedQuestion) -> tuple[str, tuple[Any, ...]]:
        """Build a broad candidate-fetching SQL for scored_recommend.

        Fetches up to 20 in-stock products with ratings, so the Python scoring
        engine can re-rank them by scene-specific weights.
        """
        table = parsed.table
        limit = parsed.limit or 5
        fetch_n = max(limit * 4, 20)  # pull more candidates than we need

        if table == "phone_info":
            cols = "p.model_name, p.brand, p.price, p.battery_capacity, p.storage, p.chip, p.stock, p.sales"
        elif table == "laptop_info":
            cols = "p.model_name, p.brand, p.price, p.cpu, p.memory, p.stock, p.sales"
        else:
            cols = "p.model_name, p.brand, p.price, p.battery_life, p.noise_cancelling, p.stock, p.sales"

        sql = f"""
        SELECT {cols},
               COALESCE(r.rating, 3.0) AS rating,
               COALESCE(r.review_count, 0) AS review_count,
               COALESCE(r.positive_rate, 0.0) AS positive_rate
        FROM {table} p
        LEFT JOIN reviews r ON r.product_table = ? AND r.model_name = p.model_name
        WHERE p.stock > 0
        ORDER BY p.sales DESC
        LIMIT ?
        """.strip()
        return sql, (table, fetch_n)

    def _score_and_rank(self, result: QueryResult) -> QueryResult:
        """Apply multi-dimensional scene-based scoring to query results."""
        if not result.rows:
            return result

        question = result.question
        table = result.parsed.table
        value = result.parsed.value
        scene = value.get("scene", "general") if isinstance(value, dict) else "general"

        scored_rows, detected_scene = score_and_rank(
            result.rows, question, table, top_n=result.parsed.limit or 5
        )
        result.rows = scored_rows
        result.parsed = ParsedQuestion(
            original=result.parsed.original,
            normalized=result.parsed.normalized,
            table=result.parsed.table,
            query_type=result.parsed.query_type,
            field=result.parsed.field,
            operator=result.parsed.operator,
            value={"scene": detected_scene},
            product_name=result.parsed.product_name,
            limit=result.parsed.limit,
        )
        return result

    def _build_sql(self, parsed: ParsedQuestion) -> tuple[str, tuple[Any, ...]]:
        table = parsed.table
        if table not in SCHEMA_MAP and table not in ("all_products", "product_specs", "product_sources"):
            return "SELECT model_name FROM phone_info WHERE 1 = 0", ()
        if parsed.field and parsed.field not in (
            "price", "stock", "sales", "battery_capacity", "battery_life",
            "noise_cancelling", "storage", "cpu", "memory", "brand",
            "weight", "screen_size", "warranty", "connectivity",
            "color_options", "release_date", "rating", "tag", "scene", "multi",
        ):
            return "SELECT model_name FROM phone_info WHERE 1 = 0", ()
        if parsed.query_type == "brand_search":
            series_clause = ""
            params = [parsed.value, parsed.value, parsed.value]
            if parsed.series_filter:
                series_clause = " AND model_name LIKE ?"
                series_pattern = f"%{parsed.series_filter}%"
                params = [
                    parsed.value, parsed.value, parsed.value,
                    series_pattern, series_pattern, series_pattern,
                ]
            return (
                f"""
                SELECT '手机' AS category, model_name, brand, price, stock
                FROM phone_info
                WHERE brand = ?{series_clause}
                UNION ALL
                SELECT '笔记本' AS category, model_name, brand, price, stock
                FROM laptop_info
                WHERE brand = ?{series_clause}
                UNION ALL
                SELECT '耳机' AS category, model_name, brand, price, stock
                FROM earphone_info
                WHERE brand = ?{series_clause}
                ORDER BY category, price ASC
                """.strip(),
                tuple(params),
            )

        if parsed.query_type == "recommend" and table == "earphone_info":
            max_price = parsed.value.get("max_price") if isinstance(parsed.value, dict) else None
            min_battery_life = parsed.value.get("min_battery_life") if isinstance(parsed.value, dict) else None
            where_parts = ["stock > 0"]
            params: list[Any] = []
            if max_price is not None:
                where_parts.append("price <= ?")
                params.append(max_price)
            if min_battery_life is not None:
                where_parts.append("battery_life >= ?")
                params.append(min_battery_life)
            params.append(parsed.limit or 5)
            return (
                f"""
                SELECT model_name, brand, price, battery_life, noise_cancelling, stock
                FROM earphone_info
                WHERE {' AND '.join(where_parts)}
                ORDER BY price ASC, battery_life DESC
                LIMIT ?
                """.strip(),
                tuple(params),
            )

        if parsed.query_type in ("price", "stock"):
            if not parsed.product_name:
                return "SELECT model_name, price FROM phone_info WHERE 1 = 0", ()
            template = QUERY_TEMPLATES[parsed.query_type]
            return template.format(table=table), (f"%{parsed.product_name}%",)

        if parsed.query_type == "filter":
            template = QUERY_TEMPLATES["filter"]
            sql = template.format(table=table, field=parsed.field, operator=parsed.operator)
            return sql, (parsed.value,)

        if parsed.query_type == "boolean_filter":
            template = QUERY_TEMPLATES["boolean_filter"]
            sql = template.format(table=table, field=parsed.field)
            return sql, (parsed.value,)

        if parsed.query_type == "count":
            return QUERY_TEMPLATES["count"].format(table=table), ()

        if parsed.query_type == "max":
            return QUERY_TEMPLATES["max"].format(table=table), ()

        if parsed.query_type == "min":
            return QUERY_TEMPLATES["min"].format(table=table), ()

        if parsed.query_type == "rank":
            return QUERY_TEMPLATES["rank"].format(table=table), (parsed.limit or 5,)

        if parsed.query_type == "recent_sales_rank":
            return (
                f"""
                SELECT s.model_name, p.brand, s.month, s.sales_volume, s.sales_amount
                FROM sales_report s
                JOIN {table} p ON p.model_name = s.model_name
                WHERE s.product_table = ?
                  AND s.month = (SELECT MAX(month) FROM sales_report WHERE product_table = ?)
                ORDER BY s.sales_volume DESC
                LIMIT ?
                """.strip(),
                (table, table, parsed.limit or 1),
            )

        if parsed.query_type == "tag_recommend":
            return (
                f"""
                SELECT p.model_name, p.brand, p.price, p.stock, r.rating, r.review_count, t.tag
                FROM product_tags t
                JOIN {table} p ON p.model_name = t.model_name
                LEFT JOIN reviews r ON r.product_table = t.product_table AND r.model_name = t.model_name
                WHERE t.product_table = ?
                  AND t.tag = ?
                  AND p.stock > 0
                ORDER BY p.price ASC, COALESCE(r.rating, 0) DESC, p.sales DESC
                LIMIT ?
                """.strip(),
                (table, parsed.value, parsed.limit or 5),
            )

        if parsed.query_type == "promotion_recommend":
            return (
                f"""
                SELECT p.model_name, p.brand, p.price, pr.promo_price, pr.discount_label,
                       r.rating, r.review_count, p.stock
                FROM promotions pr
                JOIN {table} p ON p.model_name = pr.model_name
                LEFT JOIN reviews r ON r.product_table = pr.product_table AND r.model_name = pr.model_name
                WHERE pr.product_table = ?
                  AND COALESCE(r.rating, 0) >= ?
                  AND p.stock > 0
                ORDER BY pr.promo_price ASC, r.rating DESC
                LIMIT ?
                """.strip(),
                (table, parsed.value or 4.5, parsed.limit or 5),
            )

        if parsed.query_type == "spec_lookup":
            if not parsed.product_name:
                return "SELECT model_name FROM product_specs WHERE 1 = 0", ()
            return (
                """
                SELECT model_name, release_date, color_options, weight, screen_size,
                       warranty, connectivity, spec_note
                FROM product_specs
                WHERE product_table = ?
                  AND model_name LIKE ?
                LIMIT 1
                """.strip(),
                (table, f"%{parsed.product_name}%"),
            )

        if parsed.query_type == "inventory_filter":
            return (
                f"""
                SELECT p.model_name, p.brand, i.warehouse, i.stock, i.restock_status
                FROM inventory i
                JOIN {table} p ON p.model_name = i.model_name
                WHERE i.product_table = ?
                  AND i.stock {parsed.operator} ?
                ORDER BY i.stock ASC
                """.strip(),
                (table, parsed.value),
            )

        if parsed.query_type == "restock_list":
            return (
                """
                SELECT product_table, model_name, warehouse, stock, restock_status
                FROM inventory
                WHERE restock_status = ?
                ORDER BY stock ASC, product_table ASC
                """.strip(),
                ("需要补货",),
            )

        if parsed.query_type == "brand_sales_sum":
            return (
                """
                SELECT brand, SUM(sales_volume) AS total_sales, SUM(sales_amount) AS total_amount
                FROM (
                    SELECT p.brand AS brand, s.sales_volume, s.sales_amount
                    FROM sales_report s
                    JOIN phone_info p ON s.product_table = 'phone_info' AND s.model_name = p.model_name
                    UNION ALL
                    SELECT l.brand AS brand, s.sales_volume, s.sales_amount
                    FROM sales_report s
                    JOIN laptop_info l ON s.product_table = 'laptop_info' AND s.model_name = l.model_name
                    UNION ALL
                    SELECT e.brand AS brand, s.sales_volume, s.sales_amount
                    FROM sales_report s
                    JOIN earphone_info e ON s.product_table = 'earphone_info' AND s.model_name = e.model_name
                ) brand_sales
                WHERE brand = ?
                GROUP BY brand
                """.strip(),
                (parsed.value,),
            )

        if parsed.query_type == "hot_low_stock":
            return (
                f"""
                SELECT p.model_name, p.brand, s.sales_volume, i.stock, i.restock_status
                FROM sales_report s
                JOIN inventory i ON i.product_table = s.product_table AND i.model_name = s.model_name
                JOIN {table} p ON p.model_name = s.model_name
                WHERE s.product_table = ?
                  AND s.month = (SELECT MAX(month) FROM sales_report WHERE product_table = ?)
                  AND s.sales_volume >= ?
                  AND i.stock < 10
                ORDER BY s.sales_volume DESC, i.stock ASC
                LIMIT ?
                """.strip(),
                (table, table, parsed.value or 500, parsed.limit or 5),
            )

        if parsed.query_type == "compare":
            ref_product = parsed.value.get("reference_product") if isinstance(parsed.value, dict) else ""
            comp_field = parsed.value.get("field", "price") if isinstance(parsed.value, dict) else "price"
            comp_dir = parsed.value.get("direction", "<") if isinstance(parsed.value, dict) else "<"
            order_dir = "ASC" if comp_dir == "<" else "DESC"
            return (
                f"""
                SELECT model_name, {comp_field}
                FROM {table}
                WHERE {comp_field} {comp_dir} (
                    SELECT {comp_field} FROM {table} WHERE model_name LIKE ?
                )
                ORDER BY {comp_field} {order_dir}
                LIMIT ?
                """.strip(),
                (f"%{ref_product}%", parsed.limit or 5),
            )

        if parsed.query_type == "cross_compare":
            product_a = parsed.value.get("product_a", "") if isinstance(parsed.value, dict) else ""
            product_b = parsed.value.get("product_b", "") if isinstance(parsed.value, dict) else ""
            schema_fields = SCHEMA_MAP.get(table, SCHEMA_MAP["phone_info"])
            cols = ", ".join(schema_fields.fields)
            return (
                f"""
                SELECT {cols}
                FROM {table}
                WHERE model_name LIKE ? OR model_name LIKE ?
                """.strip(),
                (f"%{product_a}%", f"%{product_b}%"),
            )

        if parsed.query_type == "follow_up":
            # 从上下文中取上一轮的结果集
            last_turn = None
            # context 由 ask_with_context 传入
            conditions = parsed.value if isinstance(parsed.value, list) else []
            where_parts = ["stock > 0"]
            params: list[Any] = []

            for c in conditions:
                fld = c["field"]
                op = c["operator"]
                val = c["value"]
                if fld == "noise_cancelling":
                    where_parts.append(f"noise_cancelling {op} ?")
                    params.append(val)
                elif fld == "storage":
                    where_parts.append(f"storage LIKE ?")
                    params.append(val)
                elif fld == "rating":
                    where_parts.append("COALESCE(r.rating, 0) >= ?")
                    params.append(float(val))
                else:
                    where_parts.append(f"{fld} {op} ?")
                    params.append(
                        int(val) if isinstance(val, str) and val.isdigit() else val
                    )
            params.append(parsed.limit or 10)
            where_clause = " AND ".join(where_parts)

            has_rating = any(c["field"] == "rating" for c in conditions)
            if has_rating:
                join_clause = "LEFT JOIN reviews r ON r.product_table = ? AND r.model_name = p.model_name"
                params.insert(0, table)
                sql = f"""
                SELECT p.*, COALESCE(r.rating, 0) AS rating
                FROM {table} p
                {join_clause}
                WHERE {where_clause}
                ORDER BY p.price ASC
                LIMIT ?
                """.strip()
            else:
                sql = f"""
                SELECT *
                FROM {table}
                WHERE {where_clause}
                ORDER BY price ASC
                LIMIT ?
                """.strip()
            return sql, tuple(params)

        if parsed.query_type == "multi_filter":
            conditions = parsed.value if isinstance(parsed.value, list) else []
            where_parts = ["stock > 0"]
            params: list[Any] = []
            for c in conditions:
                fld = c["field"]
                op = c["operator"]
                val = c["value"]
                if fld == "noise_cancelling":
                    where_parts.append(f"noise_cancelling = ?")
                    params.append(val)
                elif fld == "storage":
                    where_parts.append(f"storage LIKE ?")
                    params.append(val)
                elif fld == "rating":
                    where_parts.append("COALESCE(r.rating, 0) >= ?")
                    params.append(float(val))
                else:
                    where_parts.append(f"{fld} {op} ?")
                    params.append(
                        int(val) if isinstance(val, str) and val.isdigit() else val
                    )
            params.append(parsed.limit or 10)
            where_clause = " AND ".join(where_parts)

            # 如果有 rating 条件, 需要 JOIN reviews
            has_rating = any(c["field"] == "rating" for c in conditions)
            if has_rating:
                join_clause = "LEFT JOIN reviews r ON r.product_table = ? AND r.model_name = p.model_name"
                params.insert(0, table)
                sql = f"""
                SELECT p.*, COALESCE(r.rating, 0) AS rating
                FROM {table} p
                {join_clause}
                WHERE {where_clause}
                ORDER BY p.price ASC
                LIMIT ?
                """.strip()
            else:
                sql = f"""
                SELECT *
                FROM {table}
                WHERE {where_clause}
                ORDER BY price ASC
                LIMIT ?
                """.strip()
            return sql, tuple(params)

        if parsed.query_type == "scored_recommend":
            return self._build_scored_recommend_sql(parsed)

        return "SELECT model_name FROM phone_info WHERE 1 = 0", ()


def _elapsed_ms(start: float) -> int:
    return max(1, int((perf_counter() - start) * 1000))
