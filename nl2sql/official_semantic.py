from __future__ import annotations

import re
from dataclasses import dataclass

import sqlglot
from sqlglot import expressions as exp

from .dynamic_schema import SchemaCatalog


@dataclass(frozen=True)
class SemanticIssue:
    code: str
    message: str


_COMPARISON_WORDS = {
    "超过": ">",
    "大于": ">",
    "至少": ">=",
    "不低于": ">=",
    "达到": ">=",
    "不超过": "<=",
    "至多": "<=",
    "低于": "<",
    "小于": "<",
}

_SQL_COMPARISON_TYPES = {
    exp.GT: ">",
    exp.GTE: ">=",
    exp.LT: "<",
    exp.LTE: "<=",
}


def audit_sql_semantics(
    question: str,
    sql: str,
    catalog: SchemaCatalog,
) -> tuple[SemanticIssue, ...]:
    """Return high-confidence semantic mismatches without changing SQL."""
    try:
        statement = sqlglot.parse_one(sql, read="mysql")
    except Exception:
        return ()

    table_names = {
        table.name
        for table in statement.find_all(exp.Table)
        if table.name in catalog.table_names
    }
    tables = tuple(catalog.get(name) for name in table_names)
    issues: list[SemanticIssue] = []
    issues.extend(_audit_projection(question, statement, tables))
    issues.extend(_audit_comparisons(question, statement))
    return tuple(dict.fromkeys(issues))


def _audit_projection(
    question: str,
    statement: exp.Expression,
    tables: tuple,
) -> list[SemanticIssue]:
    requested_text = _requested_projection_text(question)
    if not requested_text or not tables:
        return []
    if next(statement.find_all(exp.Star), None) is not None:
        return []

    requested_normalized = _normalize(requested_text)
    selected_columns = {
        column.name
        for expression in statement.expressions
        for column in expression.find_all(exp.Column)
    }
    selected_columns.update(
        expression.alias for expression in statement.expressions if expression.alias
    )
    selected_columns.update(
        literal.this
        for expression in statement.expressions
        for literal in expression.find_all(exp.Literal)
        if literal.is_string
    )
    matched_columns: list[tuple[str, str]] = []
    for table in tables:
        for column in table.columns:
            matching_tokens = [
                token
                for token in _column_tokens(column.name)
                if len(token) >= 2 and token in requested_normalized
            ]
            if matching_tokens:
                matched_columns.append((column.name, max(matching_tokens, key=len)))

    requested_columns = {
        name
        for name, token in matched_columns
        if not any(
            token != other_token
            and len(other_token) > len(token)
            and token in other_token
            for _, other_token in matched_columns
        )
    }

    return [
        SemanticIssue(
            "missing_projection",
            f"问题明确要求返回字段 {name}，但 SELECT 中缺少该字段",
        )
        for name in sorted(requested_columns.difference(selected_columns))
    ]


def _audit_comparisons(
    question: str,
    statement: exp.Expression,
) -> list[SemanticIssue]:
    expectations = _comparison_expectations(question)
    if not expectations:
        return []
    issues: list[SemanticIssue] = []
    comparisons = [
        node
        for node in statement.walk()
        if type(node) in _SQL_COMPARISON_TYPES
    ]
    for field_text, number, expected_operator in expectations:
        candidates = []
        normalized_field = _normalize(field_text)
        for node in comparisons:
            column = next(node.find_all(exp.Column), None)
            literal = next(node.find_all(exp.Literal), None)
            if column is None or literal is None or not literal.is_number:
                continue
            try:
                same_number = float(literal.this) == float(number)
            except (TypeError, ValueError):
                same_number = False
            if not same_number:
                continue
            if any(token in normalized_field for token in _column_tokens(column.name)):
                candidates.append((node, column.name))
        if len(candidates) != 1:
            same_number_candidates = []
            for node in comparisons:
                literal = next(node.find_all(exp.Literal), None)
                column = next(node.find_all(exp.Column), None)
                if literal is None or column is None or not literal.is_number:
                    continue
                try:
                    if float(literal.this) == float(number):
                        same_number_candidates.append((node, column.name))
                except (TypeError, ValueError):
                    continue
            candidates = same_number_candidates if len(same_number_candidates) == 1 else []
        if len(candidates) != 1:
            continue
        node, column_name = candidates[0]
        actual_operator = _SQL_COMPARISON_TYPES[type(node)]
        if actual_operator != expected_operator:
            issues.append(
                SemanticIssue(
                    "comparison_operator",
                    f"字段 {column_name} 应使用 {expected_operator} {number}，"
                    f"当前 SQL 使用 {actual_operator}",
                )
            )
    return issues


def _requested_projection_text(question: str) -> str:
    direct_markers = (
        "请按", "请把", "把", "显示", "列出", "返回", "给出", "告诉我",
    )
    candidates = []
    for marker in direct_markers:
        index = question.rfind(marker)
        if index >= 0:
            candidates.append(question[index + len(marker) :])
    if candidates:
        return min(candidates, key=len)

    suffix = re.search(
        r"(?:它们的|各自的)?([^，。？！?]{2,120}?)"
        r"(?:分别是什么|分别是多少|分别是怎样|各是什么|各是多少)",
        question,
    )
    return suffix.group(1) if suffix else ""


def _comparison_expectations(question: str) -> list[tuple[str, str, str]]:
    words = "|".join(sorted(map(re.escape, _COMPARISON_WORDS), key=len, reverse=True))
    pattern = re.compile(
        rf"(?P<field>[\u4e00-\u9fffA-Za-z0-9_\-]{{2,24}}?)"
        rf"(?P<word>{words})(?P<number>\d+(?:\.\d+)?)"
    )
    return [
        (match.group("field"), match.group("number"), _COMPARISON_WORDS[match.group("word")])
        for match in pattern.finditer(question)
    ]


def _column_tokens(column_name: str) -> set[str]:
    normalized = _normalize(column_name)
    base = _normalize(column_name.split("_", 1)[0])
    without_unit = re.sub(
        r"(?:ghz|mhz|khz|hz|nit|tops|gb|tb|mb|wh|mah|kmh|km|kg|mm|cm|db|fps|min|rpm|w|h|l|g)$",
        "",
        normalized,
    )
    tokens = {
        token for token in (normalized, base, without_unit) if len(token) >= 2
    }
    parts = [_normalize(part) for part in column_name.split("_") if part]
    if len(parts) == 2 and all(re.search(r"[\u4e00-\u9fff]", part) for part in parts):
        tokens.add(parts[1] + parts[0])
    return tokens


def _normalize(value: str) -> str:
    return re.sub(r"[^0-9a-z\u4e00-\u9fff]+", "", value.lower())
