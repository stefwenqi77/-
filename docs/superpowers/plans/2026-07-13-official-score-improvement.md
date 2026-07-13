# Official Score Improvement Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在保持官方提交合同不变的前提下，减少无关 Schema 和 Prompt 长度，修复主要投影列、比较符与枚举值语义错误，并生成经过回归验证的新 613 条预测。

**Architecture:** `SchemaCatalog` 负责高精度领域路由和受预算约束的值提示；`official_nl2sql` 负责同表同结构示例检索；新增独立语义审计模块检查生成 SQL 与问题的结构一致性，并把明确错误交给一次定向修复。所有改动先在 200 条开发验证集和离线单元测试中验证，再生成新的测试集文件。

**Tech Stack:** Python 3.11、unittest、sqlglot、openpyxl、SQLite、DeepSeek API。

---

## File Map

- Modify `nl2sql/dynamic_schema.py`: 领域路由、笔记本子表选择、低基数枚举索引、按问题生成值提示。
- Modify `nl2sql/official_nl2sql.py`: 结构感知 few-shot、语义审计接入、定向一次修复。
- Create `nl2sql/official_semantic.py`: 只读 SQL 语义审计，不负责数据库执行或危险字符串替换。
- Modify `tests/test_official_adapter.py`: 路由、值提示、few-shot、语义审计和修复回归。
- Create `scripts/analyze_official_predictions.py`: 输出候选表、Prompt、SQL 结构和时延统计。
- Modify `NL2SQL项目审查与迭代记录（new）(2).md`: 记录官方分数、根因、修改与验证结果。

### Task 1: 收紧候选 Schema

**Files:**
- Modify: `tests/test_official_adapter.py`
- Modify: `nl2sql/dynamic_schema.py`

- [x] **Step 1: Write failing routing tests**

```python
def test_explicit_product_domain_does_not_pull_laptop_tables(self):
    cases = {
        "列出空调的品牌和型号": {"air_conditioner"},
        "列出头戴式耳机的品牌和型号": {"headphones"},
        "列出微单相机的品牌和型号": {"digital_camera"},
        "列出电动车的品牌和型号": {"electric_vehicle"},
        "列出台式机的品牌和型号": {"desktop_computer"},
    }
    for question, expected in cases.items():
        actual = {table.name for table in self.catalog.select_relevant_tables(question)}
        self.assertEqual(expected, actual)

def test_laptop_route_adds_only_required_join_tables(self):
    selected = self.catalog.select_relevant_tables(
        "LG笔记本的型号名称、屏幕亮度和官方指导价"
    )
    self.assertEqual(
        {"computer_join_main", "computer_join_config"},
        {table.name for table in selected},
    )
```

- [x] **Step 2: Run tests and verify RED**

Run: `python -m unittest tests.test_official_adapter.OfficialSchemaTests.test_explicit_product_domain_does_not_pull_laptop_tables tests.test_official_adapter.OfficialSchemaTests.test_laptop_route_adds_only_required_join_tables -v`

Expected: FAIL because current generic aliases return 4～6 tables and always append all laptop tables.

- [x] **Step 3: Implement domain-first routing**

Add explicit marker maps and helpers in `dynamic_schema.py`:

```python
OFFICIAL_DOMAIN_MARKERS = {
    "air_conditioner": ("空调", "柜机", "壁挂式", "制冷", "制热", "冷媒"),
    "desktop_computer": ("台式机", "台式电脑", "台式主机"),
    "digital_camera": ("相机", "微单", "卡片机", "摄影"),
    "electric_vehicle": ("电动车", "电动自行车", "电摩", "整车"),
    "headphones": ("耳机", "头戴式", "入耳式", "真无线"),
    "laptop": ("笔记本", "笔电", "轻薄本", "游戏本"),
}
```

For an explicit single-table domain return exactly that table. For `laptop`, return main plus config/price only when question-matched columns or laptop business markers require them. Entity-index matches take priority when no explicit domain exists. Scored fallback remains limited to two tables.

- [x] **Step 4: Run focused tests and full adapter tests**

Run: `python -m unittest tests.test_official_adapter -v`

Expected: all tests pass.

- [x] **Step 5: Run 200-case candidate analysis**

Expected: gold table recall 200/200, average candidate table count no more than 2.0.

### Task 2: Add bounded categorical value hints

**Files:**
- Modify: `tests/test_official_adapter.py`
- Modify: `nl2sql/dynamic_schema.py`
- Modify: `nl2sql/official_nl2sql.py`

- [x] **Step 1: Write failing value-hint tests**

```python
def test_question_relevant_enum_hint_uses_complete_database_value(self):
    indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
    tables = indexed.select_relevant_tables("支持Wi-Fi 6E无线网卡的台式机")
    hints = indexed.to_value_hints(tables, question="支持Wi-Fi 6E无线网卡的台式机")
    self.assertIn("无线网卡标准", hints)
    self.assertIn("Wi-Fi 6E（802.11ax）", hints)

def test_irrelevant_enum_values_are_not_dumped_into_prompt(self):
    indexed = self.catalog.with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
    tables = indexed.select_relevant_tables("一级能效空调")
    hints = indexed.to_value_hints(tables, question="一级能效空调")
    self.assertNotIn("仪表盘类型", hints)
```

- [x] **Step 2: Run tests and verify RED**

Expected: FAIL because current API accepts no question and indexes identity values only.

- [x] **Step 3: Implement low-cardinality indexes and budgets**

Extend `SchemaCatalog` with `column_value_hints: dict[tuple[str, str], tuple[str, ...]]`. While reading XLSX, retain nonempty string values only for columns with at most 20 unique values and individual values no longer than 48 characters. `to_value_hints(..., question=...)` emits only columns whose name or a contained value overlaps the normalized question, capped at 12 values per column and 1200 total characters.

- [x] **Step 4: Pass the question into prompt construction**

Change:

```python
value_hints = self.catalog.to_value_hints(relevant_tables, question=question)
```

- [x] **Step 5: Run adapter and prompt tests**

Run: `python -m unittest tests.test_official_adapter -v`

Expected: all tests pass and no unrelated value dump.

### Task 3: Structure-aware few-shot retrieval

**Files:**
- Modify: `tests/test_official_adapter.py`
- Modify: `nl2sql/official_nl2sql.py`

- [x] **Step 1: Write failing retrieval tests**

```python
def test_example_retrieval_prefers_same_table_and_shape(self):
    examples = [
        {"query": "价格最低的耳机是哪款", "sql": "SELECT 型号 FROM headphones ORDER BY 价格_元 LIMIT 1", "table": "headphones", "type": 10},
        {"query": "价格低于5000的相机", "sql": "SELECT 型号 FROM digital_camera WHERE 价格_元 < 5000", "table": "digital_camera", "type": 2},
        {"query": "续航最长的耳机是哪款", "sql": "SELECT 型号 FROM headphones ORDER BY 耳机续航时长_h DESC LIMIT 1", "table": "headphones", "type": 10},
    ]
    selected = retrieve_examples(
        "降噪最强的耳机是哪款", examples, limit=2, table_names={"headphones"}
    )
    self.assertEqual("续航最长的耳机是哪款", selected[0]["query"])
```

- [x] **Step 2: Run test and verify RED**

Expected: FAIL because `table_names` is not supported and current ranking uses only character bigrams.

- [x] **Step 3: Implement table and SQL-shape weighting**

Add query shape features for range, extreme, Top-N, sort, aggregation, comparison and JOIN. Filter to examples whose table set overlaps the selected tables; rank exact table-set first, then shape overlap, then character similarity. Keep a maximum of three examples and a 2400-character example budget.

- [x] **Step 4: Pass selected table names from `_system_prompt`**

```python
examples = retrieve_examples(
    question,
    self.examples,
    limit=3,
    table_names={table.name for table in relevant_tables},
)
```

- [x] **Step 5: Run focused and full tests**

Run: `python -m unittest tests.test_official_adapter -v`

Expected: all tests pass.

### Task 4: Add semantic SQL audit and one targeted repair

**Files:**
- Create: `nl2sql/official_semantic.py`
- Modify: `tests/test_official_adapter.py`
- Modify: `nl2sql/official_nl2sql.py`

- [x] **Step 1: Write failing audit tests**

```python
def test_semantic_audit_detects_missing_requested_select_column(self):
    issues = audit_sql_semantics(
        "显示品牌、型号、续航里程和充电时间",
        "SELECT 品牌, 型号, 续航里程_km FROM electric_vehicle",
        self.catalog,
    )
    self.assertTrue(any(issue.code == "missing_projection" and "充电时间_h" in issue.message for issue in issues))

def test_semantic_audit_detects_strict_comparison_mismatch(self):
    issues = audit_sql_semantics(
        "防抖级数超过5级的相机",
        "SELECT 型号 FROM digital_camera WHERE 防抖级数_级 >= 5",
        self.catalog,
    )
    self.assertTrue(any(issue.code == "comparison_operator" for issue in issues))
```

- [x] **Step 2: Run tests and verify RED**

Expected: FAIL because `official_semantic` does not exist.

- [x] **Step 3: Implement read-only AST audit**

Create:

```python
@dataclass(frozen=True)
class SemanticIssue:
    code: str
    message: str

def audit_sql_semantics(question: str, sql: str, catalog: SchemaCatalog) -> tuple[SemanticIssue, ...]:
    ...
```

Use sqlglot to inspect selected columns, comparisons, order and limit. Only emit an issue when a question token maps uniquely to a real column/operator. Do not mutate SQL in this module.

- [x] **Step 4: Integrate one targeted repair**

After AST and execution validation, run the audit. If issues exist, pass the original SQL plus joined issue messages to `_request_plan` using the configured repair client exactly once. Validate the repaired SQL again. If it still fails, return the explicit failure rather than retrying indefinitely.

- [x] **Step 5: Verify repair-call count and valid plans**

Run: `python -m unittest tests.test_official_adapter -v`

Expected: semantic mismatch causes one repair-client call; correct SQL causes zero repair calls.

### Task 5: Add reproducible quality diagnostics

**Files:**
- Create: `scripts/analyze_official_predictions.py`
- Create: `tests/test_official_quality_analysis.py`

- [x] **Step 1: Write a failing analysis test**

Test a two-row fixture and assert count, unique SQL, P50/P95, JOIN count, parse-error count and candidate-table mean.

- [x] **Step 2: Run test and verify RED**

Run: `python -m unittest tests.test_official_quality_analysis -v`

Expected: FAIL because the analysis module does not exist.

- [x] **Step 3: Implement pure `analyze_predictions` plus CLI**

The pure function returns a JSON-serializable dictionary. The CLI reads a prediction file, optional metrics and optional questions, prints JSON, and never modifies predictions.

- [x] **Step 4: Run diagnostics on current 613 baseline**

Expected baseline includes average latency near 5.038s and P95 near 15.866s.

### Task 6: Full regression, targeted model evaluation and new submission

**Files:**
- Create: `output/prediction_val_improved_200.json`
- Create: `output/prediction_val_improved_metrics_200.json`
- Create: `output/prediction_test_improved_613.json`
- Create: `output/prediction_test_improved_metrics_613.json`
- Modify: `NL2SQL项目审查与迭代记录（new）(2).md`

- [x] **Step 1: Run all offline unit tests**

Run: `python -m unittest discover -s tests -v`

Expected: all tests pass without real API calls.

- [x] **Step 2: Measure candidate and Prompt targets**

Expected: 200/200 gold table recall, average candidates no more than 2.0, average test Prompt at least 35% shorter than 6724 characters.

- [x] **Step 3: Regenerate the 26 known validation failures first**

Use a separate output file seeded from the baseline, force indices `2,4,19,45,52,61,62,67,69,74,75,82,85,98,105,111,128,137,138,139,145,150,151,152,180,188`, and evaluate. Proceed only if failures decrease and nonempty accuracy does not regress.

- [x] **Step 4: Regenerate all 200 validation predictions**

Evaluate with `scripts/evaluate_official.py`. Required floor: at least 174/200 overall and 69/93 nonempty; record exact P50/P95 and repair rate.

- [x] **Step 5: Generate a new 613 file without overwriting the accepted baseline**

Use team ID `2075438978563178497` and output path `output/prediction_test_improved_613.json`.

- [x] **Step 6: Validate the new submission**

Run:

```powershell
python scripts\validate_official_submission.py `
  output\prediction_test_improved_613.json `
  --report reports\submission_validation_report_improved.json
```

Expected: `Valid: True`, `Results: 613/613`, `Errors: 0`.

- [x] **Step 7: Update the iteration record**

Record the official baseline score, root causes, exact code changes, offline tests, validation metrics, latency metrics, remaining limitations and the path of the new candidate submission. Do not claim a higher official score until the platform evaluates the new JSON.
