from __future__ import annotations

import re
from typing import Any


TABLE_DESCRIPTIONS = {
    "phone_info": "手机商品表",
    "laptop_info": "笔记本商品表",
    "earphone_info": "耳机商品表",
    "sales_report": "历史销售报表",
    "inventory": "库存状态表",
    "reviews": "评价摘要表",
    "promotions": "促销活动表",
    "product_tags": "用途标签表",
    "product_specs": "扩展规格表",
    "product_sources": "真实来源追溯表",
}


def explain_sql(sql: str, params: tuple[Any, ...] = ()) -> list[str]:
    """Convert a SELECT statement into short Chinese explanation steps."""
    compact = " ".join(sql.strip().split())
    upper = compact.upper()
    steps: list[str] = []

    tables = _extract_tables(compact)
    if tables:
        table_text = "、".join(
            f"{table}（{TABLE_DESCRIPTIONS.get(table, '业务数据表')}）"
            for table in tables
        )
        steps.append(f"读取数据表：{table_text}。")
    else:
        steps.append("读取查询涉及的数据表。")

    selected = _extract_selected_fields(compact)
    if selected:
        steps.append(f"返回字段：{selected}。")

    if " WHERE " in upper:
        param_text = f"；参数为 {params}" if params else ""
        steps.append(f"筛选条件：根据 WHERE 子句过滤符合用户问题的记录{param_text}。")

    if " JOIN " in upper:
        steps.append("关联逻辑：通过 JOIN 把商品基础信息与销售、库存、评价或标签等业务表连接。")

    if " GROUP BY " in upper or "SUM(" in upper or "COUNT(" in upper:
        steps.append("统计聚合：对查询结果做数量、销量或销售额等聚合计算。")

    if " ORDER BY " in upper:
        steps.append("排序规则：根据 ORDER BY 子句对候选商品排序，优先展示更符合条件的结果。")

    limit_match = re.search(r"\bLIMIT\s+(\?|\d+)", compact, flags=re.IGNORECASE)
    if limit_match:
        limit_value = _resolve_limit(limit_match.group(1), params)
        steps.append(f"返回前 {limit_value} 条结果，避免一次展示过多数据。")

    if len(steps) == 1:
        steps.append("该 SQL 是只读 SELECT 查询，通过安全校验后才会执行。")
    else:
        steps.append("执行前会经过 SQL 安全校验，只允许只读 SELECT 查询。")
    return steps


def _extract_tables(sql: str) -> list[str]:
    seen: list[str] = []
    for keyword in ("FROM", "JOIN"):
        for match in re.finditer(rf"\b{keyword}\s+([a-zA-Z_][\w]*)", sql, flags=re.IGNORECASE):
            table = match.group(1)
            if table not in seen and not table.upper().startswith("SELECT"):
                seen.append(table)
    return seen


def _extract_selected_fields(sql: str) -> str:
    match = re.search(r"\bSELECT\s+(.+?)\s+FROM\b", sql, flags=re.IGNORECASE)
    if not match:
        return ""
    fields = match.group(1)
    if len(fields) > 100:
        return fields[:97] + "..."
    return fields


def _resolve_limit(raw_limit: str, params: tuple[Any, ...]) -> Any:
    if raw_limit != "?":
        return raw_limit
    if params:
        return params[-1]
    return "若干"
