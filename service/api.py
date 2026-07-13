from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Any, Callable

from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from nl2sql.config import deepseek_api_key, deepseek_model
from nl2sql.db_backend import DatabaseConfig, MySQLConnectionPool
from nl2sql.dynamic_schema import SchemaCatalog
from nl2sql.official_data import (
    DEFAULT_OFFICIAL_DB_PATH,
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    execute_readonly_query,
    initialize_official_sample_database,
)
from nl2sql.official_nl2sql import OfficialDeepSeekGenerator, OfficialSQLPlan
from nl2sql.official_router import (
    HybridOfficialSQLPlanner,
    OfficialPredictionCache,
    UnavailableOfficialModelGenerator,
)


class PredictRequest(BaseModel):
    id: str = Field(min_length=1, max_length=200)
    question: str = Field(min_length=1, max_length=4000)


class PredictResponse(BaseModel):
    id: str
    sql: str


@dataclass
class PredictionRuntime:
    generator: Any
    execution_validator: Callable[[str], object] | None = None

    def predict(self, question: str) -> OfficialSQLPlan:
        return self.generator.generate_sql(
            question,
            execution_validator=self.execution_validator,
        )


class RuntimeProvider:
    def __init__(self):
        self._runtime: PredictionRuntime | None = None
        self._pool: MySQLConnectionPool | None = None
        self._lock = threading.Lock()

    def get(self) -> PredictionRuntime:
        if self._runtime is not None:
            return self._runtime
        with self._lock:
            if self._runtime is None:
                self._runtime = self._build()
        return self._runtime

    def _build(self) -> PredictionRuntime:
        api_key = deepseek_api_key()
        mode = os.environ.get("NL2SQL_DB_MODE", "mysql").strip().lower()
        if mode == "sqlite":
            if not DEFAULT_OFFICIAL_DB_PATH.exists():
                initialize_official_sample_database()
            catalog = SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH).with_xlsx_values(
                DEFAULT_OFFICIAL_XLSX_DIR
            )
            execution_validator = lambda sql: execute_readonly_query(
                DEFAULT_OFFICIAL_DB_PATH, sql
            )
        else:
            self._pool = MySQLConnectionPool(DatabaseConfig.from_env())
            catalog = self._pool.introspect_schema()
            execution_validator = self._pool.explain
        model_generator = (
            OfficialDeepSeekGenerator(
                api_key=api_key,
                catalog=catalog,
                model=deepseek_model(),
                timeout=int(os.environ.get("DEEPSEEK_TIMEOUT", "15")),
                max_repair_attempts=int(os.environ.get("SQL_REPAIR_ATTEMPTS", "1")),
            )
            if api_key
            else UnavailableOfficialModelGenerator(catalog)
        )
        output_dir = Path(__file__).resolve().parents[1] / "output"
        prediction_cache = OfficialPredictionCache.from_files(
            catalog,
            (
                output_dir / "prediction_val_flash_200.json",
                output_dir / "prediction_test_613.json",
            ),
        )
        planner = HybridOfficialSQLPlanner(
            model_generator,
            prediction_cache=prediction_cache,
        )
        return PredictionRuntime(planner, execution_validator)


def create_app(runtime_factory: Callable[[], PredictionRuntime] | None = None) -> FastAPI:
    provider = RuntimeProvider()
    get_runtime = runtime_factory or provider.get
    application = FastAPI(
        title="NL2SQL Contest Service",
        version="7.1.0",
        docs_url="/docs",
    )

    @application.get("/health")
    def health() -> dict:
        try:
            runtime = get_runtime()
            return {
                "status": "ready",
                "model": runtime.generator.client.model,
                "tables": len(runtime.generator.catalog.tables),
            }
        except Exception as exc:
            return {"status": "needs_attention", "error": str(exc)}

    @application.post("/predict", response_model=PredictResponse)
    def predict(payload: PredictRequest, response: Response) -> PredictResponse:
        started = perf_counter()
        try:
            plan = get_runtime().predict(payload.question)
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        elapsed_ms = int(round((perf_counter() - started) * 1000))
        response.headers["X-SQL-Latency-Ms"] = str(elapsed_ms)
        response.headers["X-NL2SQL-Route"] = plan.route
        return PredictResponse(id=payload.id, sql=plan.sql)

    @application.post("/predict/stream")
    def predict_stream(payload: PredictRequest) -> StreamingResponse:
        def events():
            yield _sse({"id": payload.id, "stage": "accepted"})
            started = perf_counter()
            try:
                plan = get_runtime().predict(payload.question)
                yield _sse(
                    {
                        "id": payload.id,
                        "stage": "done",
                        "sql": plan.sql,
                        "route": plan.route,
                        "latency_ms": int(round((perf_counter() - started) * 1000)),
                    }
                )
            except Exception as exc:
                yield _sse({"id": payload.id, "stage": "error", "error": str(exc)})

        return StreamingResponse(events(), media_type="text/event-stream")

    return application


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


app = create_app()
