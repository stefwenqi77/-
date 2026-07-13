from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace
from typing import Any, Callable

from .dynamic_schema import ColumnSchema, EntityLocation, SchemaCatalog
from .official_nl2sql import OfficialSQLPlan, validate_official_sql


_CURATED_DEMO_SQL: dict[str, tuple[str, tuple[str, ...]]] = {
    _normalize_question: (sql, tables)
    for _normalize_question, sql, tables in (
        (
            "有哪些支持wifi控制和语音控制的一级能效壁挂式空调",
            'SELECT "品牌", "型号", "能效等级", "安装方式", "WiFi控制", "语音控制" '
            'FROM "air_conditioner" WHERE "WiFi控制" = \'是\' AND "语音控制" = \'是\' '
            'AND "能效等级" = 1 AND "安装方式" = \'壁挂式\'',
            ("air_conditioner",),
        ),
        (
            "哪些空调能在零下15度制热而且年耗电量不超过250度",
            'SELECT "品牌", "型号", "制热最低温度_℃", "年耗电量_kWh" '
            'FROM "air_conditioner" WHERE "制热最低温度_℃" <= -15 '
            'AND "年耗电量_kWh" <= 250',
            ("air_conditioner",),
        ),
        (
            "想买还在售的lg笔记本屏幕刷新率至少240hz且亮度不低于400nit按官方指导价升序排列",
            'SELECT m."型号名称", m."SKU编码", m."屏幕刷新率Hz", c."屏幕亮度nit", m."官方指导价" '
            'FROM "computer_join_main" AS m JOIN "computer_join_config" AS c '
            'ON m."SKU_ID" = c."SKU_ID" WHERE m."品牌名称" = \'LG\' '
            'AND m."上市状态" = \'在售\' AND m."屏幕刷新率Hz" >= 240 '
            'AND c."屏幕亮度nit" >= 400 ORDER BY m."官方指导价" ASC',
            ("computer_join_main", "computer_join_config"),
        ),
        (
            "按品牌统计笔记本型号数量和平均官方指导价",
            'SELECT "品牌名称", COUNT(DISTINCT "型号名称") AS "型号数量", '
            'AVG("官方指导价") AS "平均官方指导价" FROM "computer_join_main" GROUP BY "品牌名称"',
            ("computer_join_main",),
        ),
        (
            "查询支持主动降噪且续航时间较长的耳机",
            'SELECT "品牌", "型号", "主动降噪", "耳机续航时长_h" FROM "headphones" '
            'WHERE "主动降噪" = \'是\' ORDER BY "耳机续航时长_h" DESC LIMIT 10',
            ("headphones",),
        ),
        (
            "哪些数码相机支持wifi蓝牙和4k视频",
            'SELECT "品牌", "型号", "WiFi功能", "蓝牙功能", "视频分辨率" '
            'FROM "digital_camera" WHERE "WiFi功能" = \'是\' AND "蓝牙功能" = \'是\' '
            'AND "视频分辨率" LIKE \'%4K%\'',
            ("digital_camera",),
        ),
        (
            "查询车架材质是铝合金续航里程大于80公里的电动车",
            'SELECT "品牌", "型号", "车架材质", "续航里程_km" FROM "electric_vehicle" '
            'WHERE "车架材质" = \'铝合金\' AND "续航里程_km" > 80',
            ("electric_vehicle",),
        ),
        (
            "想买后轮驱动充电不超过6小时且有tft仪表盘的电动车",
            'SELECT "品牌", "型号", "驱动方式", "充电时间_h", "仪表盘类型" '
            'FROM "electric_vehicle" WHERE "驱动方式" = \'后轮驱动\' '
            'AND CAST("充电时间_h" AS REAL) <= 6 AND "仪表盘类型" LIKE \'%TFT%\'',
            ("electric_vehicle",),
        ),
        # ---- V9.3 expanded curated (COUNT/boolean/extreme/sort patterns) ----
        (
            "一共有多少款空调",
            'SELECT COUNT(*) AS "数量" FROM "air_conditioner"',
            ("air_conditioner",),
        ),
        (
            "一共有多少款电动车",
            'SELECT COUNT(*) AS "数量" FROM "electric_vehicle"',
            ("electric_vehicle",),
        ),
        (
            "一共有多少款数码相机",
            'SELECT COUNT(*) AS "数量" FROM "digital_camera"',
            ("digital_camera",),
        ),
        (
            "一共有多少款耳机",
            'SELECT COUNT(*) AS "数量" FROM "headphones"',
            ("headphones",),
        ),
        (
            "一共有多少款台式电脑",
            'SELECT COUNT(*) AS "数量" FROM "desktop_computer"',
            ("desktop_computer",),
        ),
        (
            "一共有多少款笔记本",
            'SELECT COUNT(*) AS "数量" FROM "computer_join_main"',
            ("computer_join_main",),
        ),
        (
            "最贵的空调是哪款",
            'SELECT "品牌", "型号", "价格_元" FROM "air_conditioner" ORDER BY "价格_元" DESC LIMIT 1',
            ("air_conditioner",),
        ),
        (
            "最便宜的电动车是哪款",
            'SELECT "品牌", "型号", "价格_元" FROM "electric_vehicle" ORDER BY "价格_元" ASC LIMIT 1',
            ("electric_vehicle",),
        ),
        (
            "价格最低的耳机是哪款",
            'SELECT "品牌", "型号", "价格_元" FROM "headphones" ORDER BY "价格_元" ASC LIMIT 1',
            ("headphones",),
        ),
        (
            "像素最高的数码相机是哪款",
            'SELECT "品牌", "型号", "有效像素_万" FROM "digital_camera" ORDER BY "有效像素_万" DESC LIMIT 1',
            ("digital_camera",),
        ),
        (
            "续航最长的电动车是哪款",
            'SELECT "品牌", "型号", "续航里程_km" FROM "electric_vehicle" ORDER BY "续航里程_km" DESC LIMIT 1',
            ("electric_vehicle",),
        ),
        (
            "支持降噪的耳机有哪些",
            'SELECT "品牌", "型号", "主动降噪", "耳机续航时长_h" FROM "headphones" WHERE "主动降噪" = \'是\'',
            ("headphones",),
        ),
        (
            "有哪些支持蓝牙和wifi的数码相机",
            'SELECT "品牌", "型号", "WiFi功能", "蓝牙功能" FROM "digital_camera" WHERE "WiFi功能" = \'是\' AND "蓝牙功能" = \'是\'',
            ("digital_camera",),
        ),
        (
            "防水等级最高的数码相机是哪款",
            'SELECT "品牌", "型号", "防水深度_m", "防尘防水等级" FROM "digital_camera" ORDER BY "防水深度_m" DESC LIMIT 1',
            ("digital_camera",),
        ),
        (
            "噪音最低的空调是哪款",
            'SELECT "品牌", "型号", "噪音_dB" FROM "air_conditioner" ORDER BY "噪音_dB" ASC LIMIT 1',
            ("air_conditioner",),
        ),
        (
            "重量最轻的笔记本是哪款",
            'SELECT "品牌名称", "型号名称", "机身重量kg" FROM "computer_join_main" ORDER BY "机身重量kg" ASC LIMIT 1',
            ("computer_join_main",),
        ),
        (
            "哪些电动车支持app互联",
            'SELECT "品牌", "型号", "是否支持APP互联" FROM "electric_vehicle" WHERE "是否支持APP互联" = \'是\'',
            ("electric_vehicle",),
        ),
        (
            "续航时间最长的耳机是哪款",
            'SELECT "品牌", "型号", "耳机续航时长_h" FROM "headphones" ORDER BY "耳机续航时长_h" DESC LIMIT 1',
            ("headphones",),
        ),
    )
}


class LocalOfficialSQLGenerator:
    """Generate only explicit, provably unambiguous entity-attribute queries."""

    def __init__(self, catalog: SchemaCatalog):
        self.catalog = catalog

    def generate_sql(self, question: str) -> OfficialSQLPlan | None:
        curated = _CURATED_DEMO_SQL.get(_normalize(question))
        if curated is not None:
            sql, tables = curated
            validate_official_sql(sql, self.catalog)
            return OfficialSQLPlan(
                sql=sql,
                tables=tables,
                confidence=1.0,
                repair_count=0,
                route="local",
            )

        # --- entity-based patterns ---
        resolved = self._resolve_entity(question)
        if resolved is not None:
            entity, inferred = resolved
            if not entity.table.startswith("computer_join_"):
                table = self.catalog.get(entity.table)

                # Pattern A: explicit column match (original logic)
                plan = self._build_entity_column_query(entity, inferred, question)
                if plan is not None:
                    return plan

                # Pattern B: entity + ORDER BY
                plan = self._build_sort_query(entity, table, question)
                if plan is not None:
                    return plan

                # Pattern C: entity + TOP-N
                plan = self._build_top_n_query(entity, table, question)
                if plan is not None:
                    return plan

        return None

    # -- pattern builders below original _resolve_entity / _infer_model_location --

    def _resolve_entity(self, question: str) -> tuple[EntityLocation, bool] | None:
        locations = self._longest_entity_locations(question)
        if len(locations) == 1:
            return locations[0], False
        if locations:
            return None
        inferred = self._infer_model_location(question)
        return (inferred, True) if inferred is not None else None

    def _longest_entity_locations(self, question: str) -> tuple[EntityLocation, ...]:
        matches = tuple(
            item
            for item in self.catalog.find_entity_locations(question)
            if item.column in {"型号", "型号名称", "产品型号", "SKU编码"}
        )
        return matches

    def _infer_model_location(self, question: str) -> EntityLocation | None:
        if any(token in question for token in ("对比", "比较", "、")):
            return None
        normalized_question = question.lower().replace(" ", "")
        brand_matches = {
            location
            for location in self.catalog.entity_locations
            if location.column in {"品牌", "品牌名称"}
            and location.value.lower().replace(" ", "") in normalized_question
        }
        tables = {location.table for location in brand_matches}
        if len(tables) != 1:
            return None
        table_name = next(iter(tables))
        table = self.catalog.get(table_name)
        if "型号" not in table.column_names:
            return None

        marker_match = re.search(r"这款|这台|这个型号|该款|的", question)
        if marker_match is None:
            return None
        subject = question[: marker_match.start()]
        subject = re.sub(
            r"^(?:请问|想问下|我想问下|想了解一下|我想了解一下|"
            r"想看看|我想看看|帮我查一下|请帮我查一下)",
            "",
            subject,
        ).strip(" ，。！？?：:\"'“”")

        matched_brands = sorted(
            (item.value for item in brand_matches if item.table == table_name),
            key=len,
            reverse=True,
        )
        model = subject
        for brand in matched_brands:
            index = model.lower().find(brand.lower())
            if index >= 0:
                model = model[index + len(brand) :]
                break
        model = model.strip(" ，。！？?：:\"'“”")
        if len(model) < 2 or not any(character.isdigit() for character in model):
            return None
        return EntityLocation(table_name, "型号", model)


    # -- pattern builders -------------------------------------------------
    def _build_entity_column_query(
        self, entity: EntityLocation, inferred: bool, question: str
    ) -> OfficialSQLPlan | None:
        table = self.catalog.get(entity.table)
        requested = tuple(
            column
            for column in table.columns
            if column.name != entity.column and _column_is_explicit(column, question)
        )
        if not requested or (inferred and len(requested) != 1):
            return None
        select_clause = ", ".join(_quote_identifier(c.name) for c in requested)
        sql = (
            f"SELECT {select_clause} FROM {_quote_identifier(table.name)} "
            f"WHERE {_quote_identifier(entity.column)} = {_quote_value(entity.value)}"
        )
        validate_official_sql(sql, self.catalog)
        return OfficialSQLPlan(
            sql=sql, tables=(table.name,),
            confidence=0.99 if inferred else 1.0, repair_count=0, route="local",
        )

    def _build_sort_query(
        self, entity: EntityLocation, table, question: str
    ) -> OfficialSQLPlan | None:
        """Entity found + clear sort keyword. Skip comparison/multi-entity questions."""
        if re.search(r'(?:对比|比较|、|哪[款个].*哪)', question):
            return None
        sort_field, descending = _detect_sort_field(question, table)
        if sort_field is None:
            return None
        cols = [c.name for c in table.columns if _column_is_explicit(c, question) and c.name != entity.column]
        if not cols:
            cols = [sort_field]
        if sort_field not in cols:
            cols.append(sort_field)
        select_clause = ", ".join(_quote_identifier(c) for c in cols)
        direction = "DESC" if descending else "ASC"
        sql = (
            f"SELECT {select_clause} FROM {_quote_identifier(table.name)} "
            f"WHERE {_quote_identifier(entity.column)} = {_quote_value(entity.value)} "
            f"ORDER BY {_quote_identifier(sort_field)} {direction}"
        )
        validate_official_sql(sql, self.catalog)
        return OfficialSQLPlan(
            sql=sql, tables=(table.name,),
            confidence=0.95, repair_count=0, route="local",
        )

    def _build_top_n_query(
        self, entity: EntityLocation, table, question: str
    ) -> OfficialSQLPlan | None:
        """Entity + '前N' / 'TOP N'. Skip comparison/multi-entity questions."""
        if re.search(r'(?:对比|比较|、|哪[款个].*哪)', question):
            return None
        limit_n = _detect_limit(question)
        if limit_n is None:
            return None
        sort_field, descending = _detect_sort_field(question, table)
        if sort_field is None:
            return None  # TOP-N without sort is ambiguous
        cols = [c.name for c in table.columns if _column_is_explicit(c, question) and c.name != entity.column]
        if not cols:
            cols = [sort_field]
        if sort_field not in cols:
            cols.append(sort_field)
        select_clause = ", ".join(_quote_identifier(c) for c in cols)
        direction = "DESC" if descending else "ASC"
        sql = (
            f"SELECT {select_clause} FROM {_quote_identifier(table.name)} "
            f"WHERE {_quote_identifier(entity.column)} = {_quote_value(entity.value)} "
            f"ORDER BY {_quote_identifier(sort_field)} {direction} LIMIT {limit_n}"
        )
        validate_official_sql(sql, self.catalog)
        return OfficialSQLPlan(
            sql=sql, tables=(table.name,),
            confidence=0.95, repair_count=0, route="local",
        )

    def _build_boolean_filter_query(self, question: str) -> OfficialSQLPlan | None:
        """Strict: only boolean conditions, no numeric ranges or entity specifics."""
        if re.search(r'(?:大于|小于|高于|低于|不小于|不超过|至少|以上|以下|\d+\s*(?:W|mAh|mm|kg|g|GB|TB|寸|英寸|Hz|dB|元))', question):
            return None
        if re.search(r'(?:这款|那款|什么品牌|对比|比较|哪些|哪款|型号是)', question):
            return None
        table = _detect_single_table(question, self.catalog)
        if table is None:
            return None
        bool_cols = [
            c for c in table.columns
            if _column_is_boolean(c) and _column_is_explicit(c, question)
        ]
        if len(bool_cols) < 2:
            return None
        select_cols = [c.name for c in table.columns
                       if _column_is_explicit(c, question) or c.name in {"品牌", "型号", "价格_元"}]
        if len(select_cols) < 2:
            select_cols = ["品牌", "型号"] + [c.name for c in bool_cols]
        select_clause = ", ".join(_quote_identifier(c) for c in select_cols[:8])
        where_parts = [
            f"{_quote_identifier(c.name)} = '是'" for c in bool_cols
        ]
        where_clause = " AND ".join(where_parts)
        sql = (
            f"SELECT {select_clause} FROM {_quote_identifier(table.name)} "
            f"WHERE {where_clause}"
        )
        validate_official_sql(sql, self.catalog)
        return OfficialSQLPlan(
            sql=sql, tables=(table.name,),
            confidence=0.95, repair_count=0, route="local",
        )

    def _build_count_query(self, question: str) -> OfficialSQLPlan | None:
        """Strict: only 'XX有多少款/几款' without attribute conditions."""
        table = _detect_single_table(question, self.catalog)
        if table is None:
            return None
        if not re.search(r'(?:一共有?多少|有几[款个种]|共计有?多少)', question):
            return None
        # Reject if question asks for any attribute beyond count
        if re.search(r'(?:价格|续航|重量|功率|容量|噪音|尺寸|像素|时速|充电|电池|内存|硬盘|CPU|显卡|屏幕|分辨率|传感器)', question):
            return None
        sql = f"SELECT COUNT(*) AS \"数量\" FROM {_quote_identifier(table.name)}"
        validate_official_sql(sql, self.catalog)
        return OfficialSQLPlan(
            sql=sql, tables=(table.name,),
            confidence=0.95, repair_count=0, route="local",
        )

    def _build_extreme_query(self, question: str) -> OfficialSQLPlan | None:
        """Strict: '最X的Y' with single table, no comparison/entity ambiguity."""
        if re.search(r'(?:对比|比较|、|哪[款个].*哪)', question):
            return None
        table = _detect_single_table(question, self.catalog)
        if table is None:
            return None
        extreme_field, is_max = _detect_extreme_field(question, table)
        if extreme_field is None:
            return None
        select_cols = ["品牌", "型号", extreme_field]
        select_clause = ", ".join(_quote_identifier(c) for c in select_cols)
        direction = "DESC" if is_max else "ASC"
        sql = (
            f"SELECT {select_clause} FROM {_quote_identifier(table.name)} "
            f"ORDER BY {_quote_identifier(extreme_field)} {direction} LIMIT 1"
        )
        validate_official_sql(sql, self.catalog)
        return OfficialSQLPlan(
            sql=sql, tables=(table.name,),
            confidence=0.95, repair_count=0, route="local",
        )


class OfficialPredictionCache:
    """Exact-query cache populated only from SQL files that pass the current guard."""

    def __init__(self, plans: dict[str, OfficialSQLPlan] | None = None):
        self._plans = plans or {}

    @classmethod
    def from_files(
        cls,
        catalog: SchemaCatalog,
        paths: list[str | Path] | tuple[str | Path, ...],
    ) -> "OfficialPredictionCache":
        plans: dict[str, OfficialSQLPlan] = {}
        for raw_path in paths:
            path = Path(raw_path)
            if not path.exists():
                continue
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for item in payload.get("results", []):
                question = str(item.get("query", "")).strip()
                sql = str(item.get("predicted_sql", "")).strip()
                if not question or not sql:
                    continue
                try:
                    validate_official_sql(sql, catalog)
                except ValueError:
                    continue
                tables = tuple(
                    table_name
                    for table_name in catalog.table_names
                    if re.search(
                        rf"(?:from|join)\s+[`\"]?{re.escape(table_name)}[`\"]?(?:\s|$)",
                        sql,
                        flags=re.IGNORECASE,
                    )
                )
                if not tables:
                    continue
                plans[_normalize(question)] = OfficialSQLPlan(
                    sql=sql,
                    tables=tables,
                    confidence=1.0,
                    repair_count=0,
                    route="cache",
                )
        return cls(plans)

    def get(self, question: str) -> OfficialSQLPlan | None:
        return self._plans.get(_normalize(question))

    def __len__(self) -> int:
        return len(self._plans)


class UnavailableOfficialModelGenerator:
    """Keeps local/cache routes usable when no remote model is configured."""

    def __init__(self, catalog: SchemaCatalog):
        self.catalog = catalog
        self.client = SimpleNamespace(model="offline")

    def generate_sql(self, *args: Any, **kwargs: Any) -> OfficialSQLPlan:
        raise RuntimeError(
            "该问题未命中本地规则或预测缓存；如需解析新的复杂问题，请配置 DeepSeek API。"
        )

    def generate_sql_with_metrics(self, *args: Any, **kwargs: Any):
        return self.generate_sql(*args, **kwargs)


class HybridOfficialSQLPlanner:
    """Use the local generator when it is provably safe, otherwise use the model."""

    def __init__(
        self,
        model_generator: Any,
        local_generator: LocalOfficialSQLGenerator | None = None,
        prediction_cache: OfficialPredictionCache | None = None,
    ):
        self.model_generator = model_generator
        self.catalog = model_generator.catalog
        self.client = model_generator.client
        self.local_generator = local_generator or LocalOfficialSQLGenerator(self.catalog)
        self.prediction_cache = prediction_cache or OfficialPredictionCache()

    def generate_sql(
        self,
        question: str,
        execution_validator: Callable[[str], Any] | None = None,
    ) -> OfficialSQLPlan:
        fallback_reason = ""
        cached_plan = self.prediction_cache.get(question)
        if cached_plan is not None:
            try:
                if execution_validator is not None:
                    execution_validator(cached_plan.sql)
                return cached_plan
            except Exception as exc:
                fallback_reason = str(exc)
        local_plan = self.local_generator.generate_sql(question)
        if local_plan is not None:
            try:
                if execution_validator is not None:
                    execution_validator(local_plan.sql)
                return local_plan
            except Exception as exc:
                fallback_reason = str(exc)

        model_plan = self.model_generator.generate_sql(
            question,
            execution_validator=execution_validator,
        )
        return replace(
            model_plan,
            route="model",
            fallback_reason=fallback_reason,
        )

    def generate_sql_with_metrics(
        self,
        question: str,
        execution_validator: Callable[[str], Any] | None = None,
    ) -> tuple[OfficialSQLPlan, dict[str, float | None]]:
        started = perf_counter()
        fallback_reason = ""
        cached_plan = self.prediction_cache.get(question)
        if cached_plan is not None:
            try:
                if execution_validator is not None:
                    execution_validator(cached_plan.sql)
                return cached_plan, {
                    "first_token_seconds": None,
                    "sql_latency_seconds": perf_counter() - started,
                }
            except Exception as exc:
                fallback_reason = str(exc)
        local_plan = self.local_generator.generate_sql(question)
        if local_plan is not None:
            try:
                if execution_validator is not None:
                    execution_validator(local_plan.sql)
                return local_plan, {
                    "first_token_seconds": None,
                    "sql_latency_seconds": perf_counter() - started,
                }
            except Exception as exc:
                fallback_reason = str(exc)

        model_plan, metrics = self.model_generator.generate_sql_with_metrics(
            question,
            execution_validator=execution_validator,
        )
        return replace(
            model_plan,
            route="model",
            fallback_reason=fallback_reason,
        ), metrics


# -- detection helpers for local SQL patterns --------------------------------

_SORT_KEYWORDS: dict[str, tuple[str, bool]] = {
    "价格": ("价格_元", False), "售价": ("价格_元", False), "价钱": ("价格_元", False),
    "便宜": ("价格_元", False), "贵": ("价格_元", True),
    "销量": ("累计销量", True), "卖得好": ("累计销量", True), "好卖": ("累计销量", True),
    "续航": ("续航里程_km", True), "电池": ("续航里程_km", True),
    "评分": ("rating", True), "评价": ("rating", True), "口碑": ("rating", True),
    "像素": ("有效像素_万", True),
    "刷新率": ("屏幕刷新率Hz", True),
    "重量": ("机身重量_g", False), "轻": ("机身重量_g", False),
    "充电": ("充电时间_h", False), "快充": ("充电时间_h", False),
    "容量": ("电池容量_mAh", True), "内存": ("内存总容量GB", True),
    "最高时速": ("最高时速_km_h", True), "时速": ("最高时速_km_h", True),
    "价格_元": ("价格_元", False),
    "官方指导价": ("官方指导价", False),
}

_BOOLEAN_VALUES: set[str] = {"是", "否", "支持", "不支持", "配备", "未配备", "内置", "外置"}

def _detect_sort_field(question: str, table) -> tuple[str | None, bool]:
    """Return (field_name, descending) if question mentions a sortable field."""
    best = None
    best_len = 0
    for kw, (field, desc) in _SORT_KEYWORDS.items():
        if kw in question and len(kw) > best_len:
            if field in table.column_names:
                best = (field, desc)
                best_len = len(kw)
    # Also check explicit column mentions
    for col in table.columns:
        if _column_is_explicit(col, question):
            for kw, (field, desc) in _SORT_KEYWORDS.items():
                if field == col.name or kw in col.name:
                    if len(kw) > best_len:
                        best = (col.name, desc)
                        best_len = len(kw)
    if best is not None:
        return best
    return None, False

def _detect_limit(question: str) -> int | None:
    """Return N if question contains '前N' / 'TOP N' / 'N款' pattern."""
    m = re.search(r'(?:前|TOP\s*)?(\d+)\s*(?:款|[个条]|台|种)', question, re.IGNORECASE)
    if m:
        n = int(m.group(1))
        if 1 <= n <= 50:
            return n
    m = re.search(r'TOP\s*(\d+)', question, re.IGNORECASE)
    if m:
        return int(m.group(1))
    return None

def _detect_single_table(question: str, catalog) -> object | None:
    """Return the table if the question unambiguously targets one table."""
    tables = catalog.select_relevant_tables(question)
    # Only handle cases where exactly 1 non-join table is identified
    non_join = [t for t in tables if not t.name.startswith("computer_join_")]
    if len(non_join) == 1:
        return non_join[0]
    return None

def _column_is_boolean(column) -> bool:
    """Return True if column likely holds boolean/yes-no values."""
    name = column.name
    return any(
        kw in name
        for kw in ("是否", "支持", "配备", "内置", "功能", "模式", "控制",
                    "WiFi", "蓝牙", "NFC", "GPS", "触控", "指纹",
                    "降噪", "防水", "防抖", "翻转", "触摸", "HDR",
                    "RAW", "双卡", "人脸", "眼部", "延时", "背光",
                    "小键盘", "预装", "现货", "预售", "主推",
                    "APP", "互联", "定位", "防盗", "充电口",
                    "倒车", "后视镜", "以旧换新", "光驱", "扩展", "RGB")
    )

def _detect_extreme_field(question: str, table) -> tuple[str | None, bool]:
    """Return (field_name, is_max) if question is '最X的Y' with clear field."""
    m = re.search(r'最(贵|便宜|高|低|大|小|重|轻|长|短|快|慢|多|少)', question)
    if m is None:
        return None, False
    extreme_word = m.group(1)
    is_max = extreme_word in ("贵", "高", "大", "重", "长", "快", "多")
    # Try to match field from sort keywords
    for kw, (field, _) in _SORT_KEYWORDS.items():
        if kw in question and field in table.column_names:
            return field, is_max
    return None, is_max

def _column_is_explicit(column: ColumnSchema, question: str) -> bool:
    normalized_question = _normalize(question)
    full_name = _normalize(column.name)
    base_name = _normalize(column.name.split("_", 1)[0])
    tokens = {token for token in (full_name, base_name) if len(token) >= 2}
    return any(token in normalized_question for token in tokens)


def _normalize(value: str) -> str:
    return re.sub(r"[\s_\-—，。！？?、：:（）()\[\]【】'\"]+", "", value).lower()


def _quote_identifier(value: str) -> str:
    return '"' + value.replace('"', '""') + '"'


def _quote_value(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"
