# V8 Baseline Stabilization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Produce a truthful, reproducible V8 baseline with all 103 existing tests passing without external network access, consistent documentation, safe ignore rules, and a traceable Git commit.

**Architecture:** Make the Flash/Pro model clients injectable at the `OfficialDeepSeekGenerator` boundary so unit tests isolate both calls. Then verify the whole repository, align documentation with fresh evidence, classify generated/sensitive files, and create a baseline commit without `.env`, credentials, runtime logs, PID files, or disposable databases.

**Tech Stack:** Python 3, `unittest`, `unittest.mock`, Git, Markdown, PowerShell.

---

## File responsibilities

- `nl2sql/official_nl2sql.py`: owns official SQL generation and primary/repair client selection.
- `tests/test_official_adapter.py`: verifies structured generation, AST validation, and one repair attempt without network access.
- `README.md`: reports only freshly verified project status and metrics.
- `.gitignore`: separates source/required fixtures from secrets and runtime artifacts.
- `docs/superpowers/specs/2026-07-11-v8-formal-contest-system-design.md`: approved V8 design.
- `docs/superpowers/plans/2026-07-11-v8-baseline-stabilization.md`: executable baseline plan.
- External iteration record: `C:\Users\WenQi\Desktop\NL2SQL项目审查与迭代记录（new）(2).md` records each completed milestone.

### Task 1: Make the repair client test-injectable

**Files:**
- Modify: `tests/test_official_adapter.py`
- Modify: `nl2sql/official_nl2sql.py`

- [ ] **Step 1: Change the repair test to inject a separate repair client**

In `test_generator_repairs_invalid_field_once`, create two `Mock` clients. The primary client returns invalid SQL once; the repair client returns corrected SQL once. Construct the generator with `client=primary_client` and `repair_client=repair_client`, then assert each client was called once.

```python
primary_client = Mock()
primary_client.model = "deepseek-v4-flash"
primary_client._post_json.return_value = {
    "choices": [{"message": {"content": (
        '{"sql":"SELECT 错误字段 FROM air_conditioner",'
        '"tables":["air_conditioner"],"confidence":0.4}'
    )}}]
}
repair_client = Mock()
repair_client.model = "deepseek-v4-pro"
repair_client._post_json.return_value = {
    "choices": [{"message": {"content": (
        '{"sql":"SELECT 品牌, 型号 FROM air_conditioner",'
        '"tables":["air_conditioner"],"confidence":0.9}'
    )}}]
}
generator = OfficialDeepSeekGenerator(
    api_key="test-key",
    catalog=self.catalog,
    validation_path=None,
    max_repair_attempts=1,
    client=primary_client,
    repair_client=repair_client,
)
```

- [ ] **Step 2: Run the focused test and verify RED**

Run:

```powershell
python -m unittest tests.test_official_adapter.OfficialSchemaTests.test_generator_repairs_invalid_field_once -v
```

Expected: error stating that `OfficialDeepSeekGenerator.__init__()` does not accept `client` or `repair_client`.

- [ ] **Step 3: Add optional client injection to production code**

Extend the constructor with keyword-only compatible optional clients while preserving current call sites:

```python
client: DeepSeekClient | None = None,
repair_client: DeepSeekClient | None = None,
```

Select clients as follows:

```python
self.client = client or DeepSeekClient(
    api_key=api_key,
    model=model,
    base_url=base_url,
    timeout=timeout,
)
if repair_client is not None:
    self._repair_client = repair_client
elif self.repair_model != self.primary_model:
    self._repair_client = DeepSeekClient(
        api_key=api_key,
        model=self.repair_model,
        base_url=base_url,
        timeout=timeout,
    )
else:
    self._repair_client = self.client
```

The constructor must derive `primary_model` from `self.client.model` when an injected client is used, so payload construction and model comparison remain consistent.

- [ ] **Step 4: Run the focused test and verify GREEN**

Run the same focused `unittest` command.

Expected: one test passes, both mock clients have exactly one `_post_json` call, and no HTTP request appears.

- [ ] **Step 5: Run the official adapter module**

```powershell
python -m unittest tests.test_official_adapter -v
```

Expected: all official adapter tests pass.

### Task 2: Establish the truthful full-test baseline

**Files:**
- Modify: `README.md`

- [ ] **Step 1: Run all tests freshly**

```powershell
python -m unittest discover -s tests -v
```

Expected: 103 tests pass with zero failures and zero errors. If the count changes because new tests were added, report the fresh count rather than retaining 103.

- [ ] **Step 2: Run project health check**

```powershell
python scripts/health_check.py
```

Expected: final line `Status: ready`.

- [ ] **Step 3: Verify prediction and metrics artifacts**

```powershell
$pred = Get-Content -Raw output\prediction_test_613.json | ConvertFrom-Json
$metrics = Get-Content -Raw output\prediction_val_flash_metrics_200.json | ConvertFrom-Json
if ($pred.results.Count -ne 613) { throw "Expected 613 predictions" }
if ($metrics.metrics.Count -ne 200) { throw "Expected 200 metrics" }
```

Expected: exit code 0.

- [ ] **Step 4: Update README with fresh evidence**

Set the version to `V8 baseline` and report the exact fresh test count. Preserve the measured Flash values as approximate and explicitly state that P95 does not yet meet a stable two-second target. Do not claim Docker+MySQL integration has passed.

- [ ] **Step 5: Re-run the README/UI text tests**

```powershell
python -m unittest tests.test_app_ui tests.test_deployment -v
```

Expected: all selected tests pass.

### Task 3: Classify secrets and runtime artifacts

**Files:**
- Modify: `.gitignore`
- Inspect: `.env`, `.env.example`, `output/`, `reports/`, `benchmark/`, `competition.db`, `products.db`

- [ ] **Step 1: List tracked and untracked artifact classes**

```powershell
git status --short
git ls-files
```

Expected: capture which required fixtures are tracked and which runtime files are untracked.

- [ ] **Step 2: Scan filenames and tracked text for credential patterns without printing secret values**

Use a script that reports only file path, line number and key name for `API_KEY`, `DB_PASSWORD`, bearer tokens and private-key headers. Never print matched values.

- [ ] **Step 3: Add safe ignore rules**

Ensure `.gitignore` covers:

```gitignore
.env
*.pid
output/*.log
output/*.err.log
output/*.pid
__pycache__/
*.py[cod]
.pytest_cache/
```

Do not ignore official source fixtures, the final 613 prediction selected for submission, the final metrics report, or design/plan documents.

- [ ] **Step 4: Verify ignored files**

```powershell
git check-ignore -v .env output\flash_test_613.pid output\api_smoke.log
git status --short
```

Expected: secrets/PID/logs are ignored; source and required final artifacts remain visible for intentional staging.

### Task 4: Record and commit the V8 baseline

**Files:**
- Modify: `C:\Users\WenQi\Desktop\NL2SQL项目审查与迭代记录（new）(2).md`
- Stage only reviewed repository files.

- [ ] **Step 1: Append the baseline iteration entry**

Record date/version, modified files, the network-isolation root cause, exact test output, health result, prediction counts, README changes, ignored artifact classes and remaining work.

- [ ] **Step 2: Review the staged set before committing**

```powershell
git diff --check
git diff --cached --stat
git diff --cached --name-only
```

Expected: no `.env`, secrets, PID files or runtime logs; no whitespace errors.

- [ ] **Step 3: Commit the baseline**

```powershell
git commit -m "chore: stabilize V8 contest baseline"
```

Expected: commit succeeds. If Git identity is not configured, stop and ask the user rather than inventing identity.

- [ ] **Step 4: Verify the commit and remaining worktree**

```powershell
git show --stat --oneline HEAD
git status --short
```

Expected: baseline source changes are committed; any intentionally excluded generated or personal files are clearly listed or ignored.

## Plan self-review

- Spec coverage: this plan intentionally covers only milestone 1 (baseline stability). Routing, accuracy, deployment, PDF and release each receive a separate plan after this baseline is committed.
- No placeholders: every step has a concrete action, command and expected result.
- Type consistency: both `client` and `repair_client` expose `.model` and `._post_json`; production defaults remain `DeepSeekClient` instances.
