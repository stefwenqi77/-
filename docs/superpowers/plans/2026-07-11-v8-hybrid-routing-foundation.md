# V8 Hybrid Routing Foundation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a safe local fast path for explicit entity-attribute questions and make both the official engine and contest API use one hybrid SQL planner with automatic Flash fallback.

**Architecture:** Preserve `OfficialDeepSeekGenerator` as the model generator. Add field-aware entity indexing to `SchemaCatalog`, a focused `LocalOfficialSQLGenerator`, and a `HybridOfficialSQLPlanner` that returns local SQL only when it can prove table, entity column/value, and requested output fields; otherwise it delegates unchanged to Flash/Pro.

**Tech Stack:** Python 3, SQLite, `unittest`, `sqlglot` through the existing SQL guard, FastAPI.

---

### Task 1: Preserve entity value locations in the dynamic Schema catalog

**Files:**
- Modify: `nl2sql/dynamic_schema.py`
- Modify: `tests/test_official_adapter.py`

- [ ] Add a failing test asserting that an XLSX-backed catalog resolves `KFR-32GW/BP3DN8Y-PC401(B1)` to table `air_conditioner`, column `型号`.
- [ ] Run the focused test and verify it fails because field-aware lookup does not exist.
- [ ] Add immutable `EntityLocation(table, column, value)` and `SchemaCatalog.find_entity_locations(question)`; populate locations while reading identity columns from XLSX.
- [ ] Keep `value_aliases` for existing table recall compatibility.
- [ ] Run all official adapter tests.

### Task 2: Generate safe SQL for explicit entity-attribute questions

**Files:**
- Create: `nl2sql/official_router.py`
- Create: `tests/test_official_router.py`

- [ ] Add failing tests for an explicit model and field query, SQL quote escaping, ambiguous entities, missing fields, and laptop multi-table fallback.
- [ ] Implement `LocalOfficialSQLGenerator.generate_sql(question) -> OfficialSQLPlan | None`.
- [ ] Require exactly one entity location after longest-match filtering and at least one explicitly requested output field.
- [ ] Match fields using normalized full name and the portion before a unit suffix; never infer a field absent from the question in this first slice.
- [ ] Quote identifiers with double quotes and values with escaped single quotes.
- [ ] Run generated SQL through `validate_official_sql`; return confidence `1.0`, repair count `0`, and source route `local` through planner metadata.

### Task 3: Add the hybrid planner and integrate the formal engine

**Files:**
- Modify: `nl2sql/official_router.py`
- Modify: `nl2sql/official_engine.py`
- Modify: `tests/test_official_router.py`

- [ ] Add failing tests proving explicit entity queries avoid the model and unsupported questions call the model exactly once.
- [ ] Implement `HybridOfficialSQLPlanner` with `catalog`, `client`, `generate_sql`, and `generate_sql_with_metrics` compatibility.
- [ ] For a local hit, execute the supplied validator before returning; if validation or execution fails, delegate to the model generator.
- [ ] Add `route` and `fallback_reason` to `OfficialQueryResult` without changing existing callers.
- [ ] Make `ask()` and `ask_stream()` record local/model route; local metrics must set model first token to `None`.
- [ ] Run router and official engine tests.

### Task 4: Make FastAPI use the same hybrid planner

**Files:**
- Modify: `service/api.py`
- Modify: `tests/test_service_api.py`

- [ ] Add a failing service test proving a local explicit entity query returns without calling the model generator.
- [ ] Build `HybridOfficialSQLPlanner` inside `RuntimeProvider._build()` using the same catalog and execution validator.
- [ ] Update health output to report planner/model information without breaking existing contract fields.
- [ ] Add `X-NL2SQL-Route` response header while keeping the required JSON body exactly `id` and `sql`.
- [ ] Run service tests and full 103+ test suite.

### Task 5: Measure and document the first fast-path slice

**Files:**
- Create: `scripts/evaluate_hybrid_routing.py`
- Modify: `README.md`
- Modify: external iteration record.

- [ ] Evaluate all 200 validation questions without calling the model for local misses; record local eligibility, SQL validity, execution match, and local latency.
- [ ] Report local hit count, hit accuracy, P50/P95 and fallback count.
- [ ] Do not enable any local pattern whose validation accuracy is below 100% in this first slice.
- [ ] Run full tests, health check and evaluation freshly.
- [ ] Append exact results, changed files, limitations and next patterns to the iteration record.

## Plan self-review

- This is intentionally the first routing slice, not the entire accuracy program. It creates safe boundaries and measurable fallback behavior before adding range, boolean, sorting, aggregation and JOIN templates.
- The API body remains competition-compatible.
- Model calls are avoided only when correctness can be proven by explicit entity and field matches.
