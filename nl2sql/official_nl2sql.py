from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from time import perf_counter

from .dynamic_schema import SchemaCatalog
from .llm import DEEPSEEK_BASE_URL, DeepSeekClient
from .official_data import DEFAULT_OFFICIAL_VALIDATION_PATH, load_jsonl
from .official_semantic import audit_sql_semantics
from .sql_guard import validate_sql_ast


@dataclass(frozen=True)
class OfficialSQLPlan:
    sql: str
    tables: tuple[str, ...]
    confidence: float | None = None
    repair_count: int = 0
    route: str = "model"
    fallback_reason: str = ""


class OfficialDeepSeekGenerator:
    def __init__(
        self,
        api_key: str,
        catalog: SchemaCatalog,
        model: str = "deepseek-v4-flash",
        base_url: str = DEEPSEEK_BASE_URL,
        timeout: int = 15,
        validation_path: str | Path | None = DEFAULT_OFFICIAL_VALIDATION_PATH,
        max_repair_attempts: int = 1,
        repair_model: str = "",
        client: DeepSeekClient | None = None,
        repair_client: DeepSeekClient | None = None,
    ):
        self.catalog = catalog
        self.client = client or DeepSeekClient(
            api_key=api_key,
            model=model,
            base_url=base_url,
            timeout=timeout,
        )
        self.primary_model = self.client.model
        self.repair_model = repair_model or "deepseek-v4-pro"
        # Second client for Pro-only repair (only created when model differs)
        if repair_client is not None:
            self._repair_client = repair_client
            self.repair_model = repair_client.model
        elif self.repair_model != self.primary_model:
            self._repair_client = DeepSeekClient(
                api_key=api_key,
                model=self.repair_model,
                base_url=base_url,
                timeout=timeout,
            )
        else:
            self._repair_client = self.client
        path = Path(validation_path) if validation_path else None
        self.examples = load_jsonl(path) if path and path.exists() else []
        self.max_repair_attempts = max(0, max_repair_attempts)

    def generate_sql(
        self,
        question: str,
        execution_validator: Callable[[str], Any] | None = None,
    ) -> OfficialSQLPlan:
        relevant_tables = self.catalog.select_relevant_tables(question)
        previous_sql = ""
        previous_error = ""
        for attempt in range(self.max_repair_attempts + 1):
            # Use primary model (Flash) for first attempt, repair model (Pro) for retries
            active_client = self._repair_client if attempt > 0 else self.client
            plan = self._request_plan(
                question,
                relevant_tables,
                previous_sql=previous_sql,
                previous_error=previous_error,
                repair_count=attempt,
                client=active_client,
            )
            try:
                self._validate_plan(question, plan, execution_validator)
                return plan
            except Exception as exc:
                previous_sql = plan.sql
                previous_error = str(exc)
                if attempt >= self.max_repair_attempts:
                    raise RuntimeError(
                        f"SQL 经过 {attempt} 次修复后仍不可用: {previous_error}"
                    ) from exc
        raise RuntimeError("SQL 生成失败")

    def generate_sql_with_metrics(
        self,
        question: str,
        execution_validator: Callable[[str], Any] | None = None,
    ) -> tuple[OfficialSQLPlan, dict[str, float | None]]:
        relevant_tables = self.catalog.select_relevant_tables(question)
        prompt = self._system_prompt(question, relevant_tables)
        payload = {
            "model": self.client.model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": question},
            ],
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "max_tokens": 2000,
            "stream": True,
        }
        started = perf_counter()
        first_token_seconds: float | None = None
        chunks: list[str] = []
        plan: OfficialSQLPlan | None = None
        try:
            for delta in self.client._post_json_stream("/chat/completions", payload):
                if first_token_seconds is None:
                    first_token_seconds = perf_counter() - started
                chunks.append(delta)
            parsed = _parse_json_content("".join(chunks))
            sql = str(parsed["sql"]).strip().rstrip(";").strip()
            tables = tuple(parsed.get("tables") or _extract_tables(sql))
            confidence = parsed.get("confidence")
            plan = OfficialSQLPlan(
                sql=sql,
                tables=tables,
                confidence=float(confidence) if confidence is not None else None,
            )
            self._validate_plan(question, plan, execution_validator)
        except Exception as exc:
            if self.max_repair_attempts < 1:
                raise
            previous_sql = plan.sql if plan is not None else "".join(chunks)[:2000]
            plan = self._request_plan(
                question,
                relevant_tables,
                previous_sql=previous_sql,
                previous_error=str(exc),
                repair_count=1,
                client=self._repair_client,
            )
            self._validate_plan(question, plan, execution_validator)
        return plan, {
            "first_token_seconds": first_token_seconds,
            "sql_latency_seconds": perf_counter() - started,
        }

    def _validate_plan(
        self,
        question: str,
        plan: OfficialSQLPlan,
        execution_validator: Callable[[str], Any] | None,
    ) -> None:
        validate_official_sql(plan.sql, self.catalog)
        if execution_validator is not None:
            execution_validator(plan.sql)
        issues = audit_sql_semantics(question, plan.sql, self.catalog)
        if issues:
            details = "；".join(issue.message for issue in issues)
            raise ValueError(f"SQL 语义审计失败: {details}")

    def _request_plan(
        self,
        question: str,
        relevant_tables: tuple,
        previous_sql: str,
        previous_error: str,
        repair_count: int,
        client: "DeepSeekClient" = None,
    ) -> OfficialSQLPlan:
        if client is None:
            client = self.client
        prompt = self._system_prompt(
            question,
            relevant_tables,
            previous_sql=previous_sql,
            previous_error=previous_error,
        )
        payload = {
            "model": client.model,
            "messages": [
                {"role": "system", "content": prompt},
                {"role": "user", "content": question},
            ],
            "temperature": 0.0,
            "response_format": {"type": "json_object"},
            "max_tokens": 2000,
        }
        data = client._post_json("/chat/completions", payload)
        raw_content = data["choices"][0]["message"]["content"]
        parsed = _parse_json_content(raw_content)
        sql = str(parsed["sql"]).strip().rstrip(";").strip()
        tables = tuple(parsed.get("tables") or _extract_tables(sql))
        confidence = parsed.get("confidence")
        confidence_value = float(confidence) if confidence is not None else None
        return OfficialSQLPlan(
            sql=sql,
            tables=tables,
            confidence=confidence_value,
            repair_count=repair_count,
        )

    def _system_prompt(
        self,
        question: str,
        relevant_tables: tuple,
        previous_sql: str = "",
        previous_error: str = "",
    ) -> str:
        schema_prompt = self.catalog.to_prompt(relevant_tables)
        value_hints = self.catalog.to_value_hints(
            relevant_tables,
            question=question,
        )
        examples = retrieve_examples(
            question,
            self.examples,
            limit=3,
            table_names={table.name for table in relevant_tables},
        )
        example_blocks = []
        example_characters = 0
        for item in examples:
            block = f"问题：{item['query']}\nSQL：{item['sql']}"
            if example_blocks and example_characters + len(block) > 2400:
                break
            example_blocks.append(block)
            example_characters += len(block)
        example_text = "\n".join(example_blocks)
        repair_text = ""
        if previous_error:
            repair_text = f"""
上一次 SQL：{previous_sql}
数据库或校验错误：{previous_error}
请针对错误修复 SQL，不要重复同一个错误。
"""
        return f"""你是严格的中文商品问答 NL2SQL 生成器。

要求：
1. 只返回 JSON，不要解释，不要 Markdown。
2. JSON 格式：{{"sql":"SELECT ...","tables":["table"],"confidence":0.0}}。
3. 只允许单条 SELECT，禁止分号、写操作、DDL、注释和多语句。
4. SQL 必须能在 MySQL 8.0 执行，必须使用下面真实存在的表名和中文字段名。
5. 输出 SQL 是独立可执行文本，不要使用 ?、%s 等参数占位符。
6. 严格保留问题中的 AND、OR、括号、范围、排序方向、数量限制和聚合要求。
7. 电脑主表、配置表和价格表通过 SKU_ID 关联；使用别名避免同名字段歧义。
8. 不要猜测 schema 中不存在的字段。无法确定时选择最接近的真实字段。
9. 布尔类字段（是否支持某功能、有无某特性）统一用 '是'/'否' 匹配，不要用 '支持'/'不支持'/'有'/'无'。
10. 字段值是完整字符串（如 'TFT彩色仪表盘' 不是 'TFT彩色'），参考下方数据值示例。
11. 不要添加问题未要求的 GROUP BY；只有明确要求分组对比时才使用。
12. 数值字段可能是 TEXT 类型存储，比较时使用 CAST(字段名 AS REAL)。
13. SELECT 必须覆盖问题明确要求展示的全部字段；SELECT 列顺序严格按照问题中的表达顺序。列表或多商品对比需要加入能区分记录的品牌、系列、型号或型号名称，但不要无理由重复字段。
14. 不要添加问题未要求的 ORDER BY、LIMIT、品牌条件或系列条件。只有问题明确要求排序、前N名或极值时才添加。
15. 实体标准化：品牌前缀通常不是型号值的一部分，例如“三星 NP940...”按型号值“NP940...”匹配；多个商品对比必须保留所有型号并使用 IN。
16. 字段语义必须精确：壁挂式、柜式、立柜式属于安装方式，不属于空调类型；“显卡型号”不能替换成显卡品牌；笔记本显卡优先使用 COALESCE(配置表.独显型号, 主表.显卡型号)。
17. 严格区分比较符：“至少/不低于/以上”用 >=，“超过/大于”用 >，“不超过/至多/以下”用 <=，“低于/小于”用 <。
18. 问题询问“最小/最大的是哪款”时，优先用 MIN/MAX 子查询并在 SELECT 中包含极值字段；不要用未要求的额外排序改变结果结构。

候选数据库结构：
{schema_prompt}

{value_hints}

相似开发集示例：
{example_text or '无'}
{repair_text}
"""


def retrieve_examples(
    question: str,
    examples: list[dict[str, Any]],
    limit: int = 3,
    table_names: set[str] | None = None,
) -> list[dict[str, Any]]:
    question_tokens = _character_bigrams(question)
    question_shape = _query_shape(question)
    scored = []
    for index, item in enumerate(examples):
        candidate = str(item.get("query", ""))
        if not candidate or candidate.strip() == question.strip():
            continue
        candidate_tables = _example_tables(item)
        exact_table_set = 0
        if table_names:
            if not candidate_tables.intersection(table_names):
                continue
            exact_table_set = int(candidate_tables == table_names)
        candidate_tokens = _character_bigrams(candidate)
        union = question_tokens | candidate_tokens
        similarity = len(question_tokens & candidate_tokens) / max(1, len(union))
        candidate_shape = _query_shape(candidate, str(item.get("sql", "")))
        shape_union = question_shape | candidate_shape
        shape_similarity = len(question_shape & candidate_shape) / max(1, len(shape_union))
        scored.append(
            (exact_table_set, shape_similarity, similarity, -index, item)
        )
    scored.sort(key=lambda value: value[:4], reverse=True)
    return [
        item
        for exact, shape, similarity, _, item in scored[:limit]
        if exact or shape > 0 or similarity > 0
    ]


def validate_official_sql(sql: str, catalog: SchemaCatalog) -> None:
    normalized = re.sub(r"\s+", " ", sql.strip()).lower()
    if not normalized.startswith("select "):
        raise ValueError("只允许生成 SELECT SQL")
    if ";" in normalized or "--" in normalized or "/*" in normalized:
        raise ValueError("SQL 不允许分号、注释或多语句")
    blocked = (
        "insert",
        "update",
        "delete",
        "drop",
        "alter",
        "create",
        "replace",
        "truncate",
        "attach",
        "pragma",
        "grant",
        "revoke",
    )
    if any(re.search(rf"\b{keyword}\b", normalized) for keyword in blocked):
        raise ValueError("SQL 包含禁止关键字")
    if "?" in sql or "%s" in normalized:
        raise ValueError("官方预测 SQL 不允许参数占位符")
    tables = set(_extract_tables(sql))
    unknown = tables.difference(catalog.table_names)
    if unknown:
        raise ValueError(f"SQL 使用了未知数据表: {', '.join(sorted(unknown))}")
    if not tables:
        raise ValueError("SQL 没有引用数据表")
    ast_result = validate_sql_ast(sql, catalog, dialect="mysql")
    if not ast_result.valid:
        raise ValueError("；".join(ast_result.errors))


def _parse_json_content(content: str) -> dict[str, Any]:
    cleaned = content.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"大模型返回的 JSON 无法解析: {cleaned[:200]}") from exc
    if not isinstance(parsed, dict) or not parsed.get("sql"):
        raise RuntimeError("大模型返回内容缺少 sql 字段")
    return parsed


def _extract_tables(sql: str) -> tuple[str, ...]:
    matches = re.findall(
        r'\b(?:FROM|JOIN)\s+["`\[]?([A-Za-z_][A-Za-z0-9_]*)',
        sql,
        flags=re.IGNORECASE,
    )
    return tuple(dict.fromkeys(matches))


def _character_bigrams(value: str) -> set[str]:
    normalized = re.sub(r"\s+", "", value.lower())
    if len(normalized) < 2:
        return {normalized} if normalized else set()
    return {normalized[index : index + 2] for index in range(len(normalized) - 1)}


def _example_tables(item: dict[str, Any]) -> set[str]:
    raw = item.get("table")
    if isinstance(raw, list):
        return {str(value) for value in raw}
    if isinstance(raw, str) and raw.strip().startswith("["):
        try:
            parsed = ast.literal_eval(raw)
        except (SyntaxError, ValueError):
            parsed = []
        if isinstance(parsed, list):
            return {str(value) for value in parsed}
    if isinstance(raw, str) and raw.strip():
        return {raw.strip()}
    return set(_extract_tables(str(item.get("sql", ""))))


def _query_shape(question: str, sql: str = "") -> set[str]:
    combined = f"{question} {sql}".lower()
    features: set[str] = set()
    patterns = {
        "extreme": r"(?:最[高低大小贵便宜强深重轻长短快慢多少]|最大|最小|最高|最低|\b(?:min|max)\s*\()",
        "top_n": r"(?:前\s*\d+|top\s*\d+|\border\s+by\b.*\blimit\b)",
        "sort": r"(?:排序|升序|降序|从高到低|从低到高|\border\s+by\b)",
        "range": r"(?:在\s*\d+.*(?:到|至).*\d+|介于|之间|\bbetween\b)",
        "aggregate": r"(?:平均|总和|合计|数量|多少(?:款|个|台)|\b(?:count|sum|avg)\s*\()",
        "comparison": r"(?:对比|比较|分别|各自)",
        "join": r"(?:\bjoin\b|成交|渠道|配置里|对应配置)",
        "or": r"(?:或者|任一|\bor\b)",
    }
    for name, pattern in patterns.items():
        if re.search(pattern, combined, flags=re.IGNORECASE | re.DOTALL):
            features.add(name)
    if not features:
        features.add("filter")
    return features
