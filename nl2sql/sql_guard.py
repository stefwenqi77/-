from __future__ import annotations

from dataclasses import dataclass

from .dynamic_schema import SchemaCatalog


@dataclass(frozen=True)
class SQLValidationResult:
    valid: bool
    tables: tuple[str, ...] = ()
    columns: tuple[str, ...] = ()
    errors: tuple[str, ...] = ()


def validate_sql_ast(
    sql: str,
    catalog: SchemaCatalog,
    dialect: str = "mysql",
) -> SQLValidationResult:
    try:
        import sqlglot
        from sqlglot import expressions as exp
    except ImportError as exc:
        raise RuntimeError("SQL AST 校验需要安装 sqlglot>=25") from exc

    errors: list[str] = []
    try:
        statements = sqlglot.parse(sql, read=dialect)
    except Exception as exc:
        return SQLValidationResult(False, errors=(f"SQL 语法解析失败: {exc}",))
    if len(statements) != 1:
        return SQLValidationResult(False, errors=("只允许一条 SQL 语句",))
    statement = statements[0]
    if not isinstance(statement, exp.Query):
        return SQLValidationResult(False, errors=("只允许 SELECT/UNION 查询",))

    table_nodes = list(statement.find_all(exp.Table))
    table_names = tuple(dict.fromkeys(node.name for node in table_nodes))
    unknown_tables = sorted(set(table_names).difference(catalog.table_names))
    if unknown_tables:
        errors.append(f"未知数据表: {', '.join(unknown_tables)}")
    if not table_names:
        errors.append("SQL 没有引用数据表")

    alias_to_table = {
        node.alias_or_name: node.name
        for node in table_nodes
        if node.name in catalog.table_names
    }
    referenced_tables = [
        catalog.get(name) for name in table_names if name in catalog.table_names
    ]
    output_aliases = {
        expression.alias
        for expression in statement.expressions
        if getattr(expression, "alias", "")
    }
    column_names: list[str] = []
    unknown_columns: set[str] = set()
    for column in statement.find_all(exp.Column):
        if column.is_star:
            continue
        name = column.name
        column_names.append(name)
        if name in output_aliases:
            continue
        qualifier = column.table
        if qualifier:
            table_name = alias_to_table.get(qualifier, qualifier)
            if table_name not in catalog.table_names:
                unknown_columns.add(f"{qualifier}.{name}")
                continue
            if name not in catalog.get(table_name).column_names:
                unknown_columns.add(f"{qualifier}.{name}")
            continue
        if not any(name in table.column_names for table in referenced_tables):
            unknown_columns.add(name)
    if unknown_columns:
        errors.append(f"未知字段: {', '.join(sorted(unknown_columns))}")

    return SQLValidationResult(
        valid=not errors,
        tables=table_names,
        columns=tuple(dict.fromkeys(column_names)),
        errors=tuple(errors),
    )

