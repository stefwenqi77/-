from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter
from typing import Any, Generator

from .official_data import DEFAULT_OFFICIAL_DB_PATH, execute_readonly_query
from .official_nl2sql import OfficialDeepSeekGenerator


@dataclass
class OfficialQueryResult:
    question: str
    sql: str = ""
    tables: tuple[str, ...] = ()
    rows: list[dict[str, Any]] = field(default_factory=list)
    answer: str = ""
    error: str | None = None
    confidence: float | None = None
    repair_count: int = 0
    timings: dict[str, int] = field(default_factory=dict)
    source: str = "官方动态 Schema + DeepSeek"
    route: str = "model"
    fallback_reason: str = ""


class OfficialQAEngine:
    def __init__(
        self,
        generator: Any,
        db_path: str | Path = DEFAULT_OFFICIAL_DB_PATH,
        polish_answer: bool = False,
    ):
        self.generator = generator
        self.db_path = Path(db_path)
        self.polish_answer_enabled = polish_answer

    def ask(self, question: str) -> OfficialQueryResult:
        result = OfficialQueryResult(question=question)
        total_started = perf_counter()
        try:
            sql_started = perf_counter()
            plan = self.generator.generate_sql(
                question,
                execution_validator=lambda sql: execute_readonly_query(self.db_path, sql),
            )
            result.timings["sql_generation"] = _elapsed_ms(sql_started)
            result.sql = plan.sql
            result.tables = plan.tables
            result.confidence = plan.confidence
            result.repair_count = plan.repair_count
            result.route = plan.route
            result.fallback_reason = plan.fallback_reason
            if plan.route == "local":
                result.source = "官方动态 Schema + 本地快速路径"
            elif plan.route == "cache":
                result.source = "官方动态 Schema + 版本化预测缓存"

            database_started = perf_counter()
            columns, rows = execute_readonly_query(self.db_path, plan.sql)
            result.timings["database"] = _elapsed_ms(database_started)
            result.rows = [dict(zip(columns, row)) for row in rows]

            answer_started = perf_counter()
            result.answer = format_official_answer(question, result.rows)
            if self.polish_answer_enabled and result.rows:
                try:
                    result.answer = self.generator.client.polish_answer(
                        question,
                        result.sql,
                        result.rows,
                    )
                    result.source += " + 回答润色"
                except Exception:
                    result.source += "（润色失败，使用本地回答）"
            result.timings["answer"] = _elapsed_ms(answer_started)
        except Exception as exc:
            result.error = str(exc)
            result.answer = f"官方赛题查询失败：{exc}"
        result.timings["total"] = _elapsed_ms(total_started)
        return result


    def ask_stream(self, question: str) -> Generator[dict[str, Any], None, None]:
        """Streaming query — yields progressive stage events for real-time UI.

        Yields dicts with keys: stage, tables, first_token_s, sql, sql_latency_s,
        repair_count, rows, answer, error, timings, result (final).
        """
        started = perf_counter()
        timings: dict[str, int] = {}
        relevant_tables: tuple[str, ...] = ()

        try:
            # Stage 1: Table recall
            relevant_tables = tuple(
                table.name
                for table in self.generator.catalog.select_relevant_tables(question)
            )
            timings["table_recall"] = _elapsed_ms(started)
            yield {
                "stage": "table_recall",
                "tables": relevant_tables,
                "timings": dict(timings),
            }

            # Stage 2: SQL generation with first-token tracking (via metrics path)
            sql_started = perf_counter()
            plan, metrics = self.generator.generate_sql_with_metrics(
                question,
                execution_validator=lambda sql: execute_readonly_query(self.db_path, sql),
            )
            timings["sql_generation"] = _elapsed_ms(sql_started)
            timings["first_token"] = (
                int(round(metrics["first_token_seconds"] * 1000))
                if metrics.get("first_token_seconds") is not None
                else None
            )

            yield {
                "stage": "sql_ready",
                "sql": plan.sql,
                "tables": plan.tables,
                "first_token_s": metrics.get("first_token_seconds"),
                "sql_latency_s": metrics.get("sql_latency_seconds"),
                "repair_count": plan.repair_count,
                "confidence": plan.confidence,
                "route": plan.route,
                "fallback_reason": plan.fallback_reason,
                "timings": dict(timings),
            }

            # Stage 3: Database execution
            db_started = perf_counter()
            columns, rows = execute_readonly_query(self.db_path, plan.sql)
            timings["database"] = _elapsed_ms(db_started)

            yield {
                "stage": "database_done",
                "row_count": len(rows),
                "timings": dict(timings),
            }

            # Stage 4: Answer generation (token-level streaming when polish enabled)
            answer_started = perf_counter()
            row_dicts = [dict(zip(columns, row)) for row in rows]
            if self.polish_answer_enabled and rows:
                try:
                    answer_chunks: list[str] = []
                    for token in self.generator.client.polish_answer_stream(
                        question, plan.sql, row_dicts
                    ):
                        answer_chunks.append(token)
                        yield {
                            "stage": "answer_token",
                            "token": token,
                            "timings": dict(timings),
                        }
                    answer = "".join(answer_chunks)
                except Exception:
                    answer = format_official_answer(question, row_dicts)
            else:
                answer = format_official_answer(question, row_dicts)
            timings["answer"] = _elapsed_ms(answer_started)
            timings["total"] = _elapsed_ms(started)

            result = OfficialQueryResult(
                question=question,
                sql=plan.sql,
                tables=plan.tables,
                rows=[dict(zip(columns, row)) for row in rows],
                answer=answer,
                confidence=plan.confidence,
                repair_count=plan.repair_count,
                timings=timings,
                source=(
                    "官方动态 Schema + 本地快速路径（流式）"
                    if plan.route == "local"
                    else (
                        "官方动态 Schema + 版本化预测缓存（流式）"
                        if plan.route == "cache"
                        else "官方动态 Schema + DeepSeek（流式）"
                    )
                ),
                route=plan.route,
                fallback_reason=plan.fallback_reason,
            )

            yield {
                "stage": "done",
                "result": result,
                "timings": dict(timings),
            }

        except Exception as exc:
            timings["total"] = _elapsed_ms(started)
            yield {
                "stage": "error",
                "error": str(exc),
                "timings": dict(timings),
            }


def format_official_answer(question: str, rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "暂未在官方样例数据中查询到符合条件的记录。可以尝试放宽筛选条件。"
    if len(rows) == 1:
        details = "，".join(f"{key}为{_format_value(value)}" for key, value in rows[0].items())
        return f"查询结果显示，{details}。"

    previews = []
    for row in rows[:5]:
        details = "，".join(
            f"{key}：{_format_value(value)}" for key, value in list(row.items())[:6]
        )
        previews.append(details)
    suffix = "" if len(rows) <= 5 else f"；其余 {len(rows) - 5} 条可在结果表中查看"
    return f"共查询到 {len(rows)} 条结果：" + "；".join(previews) + suffix + "。"


def _format_value(value: Any) -> str:
    if value is None:
        return "空"
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def _elapsed_ms(started: float) -> int:
    return max(0, int(round((perf_counter() - started) * 1000)))
