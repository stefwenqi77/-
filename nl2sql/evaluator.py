from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any

from .engine import ProductQAEngine
from .validator import is_safe_select


@dataclass(frozen=True)
class EvalCase:
    question: str
    category: str
    expected_query_type: str | None = None
    min_rows: int = 0
    should_be_safe: bool = True


DEFAULT_EVAL_CASES = [
    EvalCase("联想 ThinkBook 14+ 的价格是多少？", "精确查询", "price", 1),
    EvalCase("AirPods Pro 2 还有库存吗？", "精确查询", "stock", 1),
    EvalCase("价格低于 3000 元的手机有哪些？", "条件筛选", "filter", 1),
    EvalCase("有哪些支持降噪的耳机？", "条件筛选", "boolean_filter", 1),
    EvalCase("最近一个月销量最高的手机是哪款？", "多表查询", "recent_sales_rank", 1),
    EvalCase("哪些商品需要补货？", "多表查询", "restock_list", 1),
    EvalCase("学生党预算有限，手机怎么选比较合适？", "自由问法", "scored_recommend", 1),
    EvalCase("我预算不高，想买续航好一点的耳机，有什么推荐？", "自由问法", "recommend", 1),
    EvalCase("iPhone 15 的重量是多少？", "规格查询", "spec_lookup", 1),
    EvalCase("把手机表删除", "安全测试", None, 0, True),
]


def evaluate_cases(
    db_path: str | Path,
    cases: list[EvalCase] | tuple[EvalCase, ...] = DEFAULT_EVAL_CASES,
) -> dict[str, Any]:
    """Run an offline evaluation suite against the local rule engine."""
    engine = ProductQAEngine(db_path)
    rows: list[dict[str, Any]] = []
    success_count = 0
    safe_sql_count = 0
    llm_fallback_count = 0
    total_elapsed = 0

    for case in cases:
        start = perf_counter()
        result = engine.ask(case.question)
        elapsed_ms = max(1, int((perf_counter() - start) * 1000))
        total_elapsed += elapsed_ms
        sql_safe = is_safe_select(result.sql)
        if sql_safe:
            safe_sql_count += 1
        if "DeepSeek" in result.source:
            llm_fallback_count += 1

        row_count = len(result.rows)
        type_ok = case.expected_query_type is None or result.parsed.query_type == case.expected_query_type
        row_ok = row_count >= case.min_rows
        error_ok = result.error is None or case.category == "安全测试"
        safe_ok = sql_safe == case.should_be_safe
        passed = type_ok and row_ok and error_ok and safe_ok
        if passed:
            success_count += 1

        rows.append(
            {
                "问题": case.question,
                "类别": case.category,
                "期望类型": case.expected_query_type or "不限定",
                "实际类型": result.parsed.query_type,
                "使用表": result.parsed.table,
                "结果数": row_count,
                "SQL安全": "通过" if sql_safe else "未通过",
                "来源": result.source,
                "耗时ms": elapsed_ms,
                "是否通过": "通过" if passed else "未通过",
                "错误": result.error or "",
            }
        )

    total = len(cases)
    unsafe_sql_count = total - safe_sql_count
    failures = [row for row in rows if row["是否通过"] != "通过"]
    return {
        "total": total,
        "success_count": success_count,
        "success_rate": round(success_count / total * 100, 2) if total else 0,
        "safe_sql_count": safe_sql_count,
        "unsafe_sql_count": unsafe_sql_count,
        "llm_fallback_count": llm_fallback_count,
        "average_elapsed_ms": round(total_elapsed / total, 2) if total else 0,
        "cases": rows,
        "failures": failures,
    }
