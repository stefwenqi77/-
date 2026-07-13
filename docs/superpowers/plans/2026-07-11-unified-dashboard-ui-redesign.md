# Unified Dashboard UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. The user explicitly requested no Git, so verification checkpoints replace commits.

**Goal:** Rebuild the shared Streamlit dashboard for both demo and official data modes, fix bidirectional data-source switching, and preserve every existing query, download, SQL-detail, routing, and backend contract.

**Architecture:** Keep `app.py` as the only UI entry and keep the existing demo/official query engines untouched. Add a small pure state module for deterministic data-source and per-mode draft/result state, then refactor presentation functions and consolidate CSS around one V9 design system. Both launchers continue to choose only the initial default mode.

**Tech Stack:** Python 3.11, Streamlit, HTML/CSS rendered through `st.markdown`, `unittest`, existing SQLite/MySQL/FastAPI backends.

---

## File Map

- Create `nl2sql/ui_state.py`: pure helpers for initial source, bidirectional selection, and per-mode state keys.
- Modify `app.py`: shared header, source selector, three-column layout, input/result/status components, CSS, responsive rules.
- Modify `tests/test_app_ui.py`: UI structure and rendering-contract tests.
- Create `tests/test_ui_state.py`: source switching and mode-isolation tests.
- Modify `tests/test_deployment.py`: launcher-default invariants.
- Modify `README.md`: current UI behavior and launch/switch instructions.
- Modify `C:/Users/WenQi/Desktop/NL2SQL项目审查与迭代记录（new）(2).md`: backup, implementation, test, and visual-QA milestones.
- Create `archive/ui-pre-v9-<timestamp>.zip`: pre-change recovery archive, excluding secrets and generated runtime files.

### Task 1: Create and verify the pre-change backup

**Files:**
- Create: `archive/ui-pre-v9-<YYYYMMDD-HHMMSS>.zip`
- Modify: `C:/Users/WenQi/Desktop/NL2SQL项目审查与迭代记录（new）(2).md`

- [ ] **Step 1: Record the current baseline evidence**

Run:

```powershell
python -m unittest discover -s tests -q
python scripts/health_check.py
```

Expected: all current tests pass and health status is `ready`.

- [ ] **Step 2: Create a filtered recovery archive before editing application code**

Use Python `zipfile` from the project root. Include source, tests, docs, official data, reports, launchers, and current validated outputs. Exclude `.env`, `.git`, `.superpowers`, `archive`, `dist`, `tmp`, `__pycache__`, `.pytest_cache`, `*.pyc`, `*.log`, `*.pid`, and generated `*.db` files.

- [ ] **Step 3: Verify backup contents and secret isolation**

Check that the archive contains `app.py`, `nl2sql/official_router.py`, `tests/test_app_ui.py`, `启动竞赛系统.bat`, and the UI design spec. Check that it contains no forbidden suffixes and that the local `DEEPSEEK_API_KEY` byte sequence is absent. Open `app.py` from the ZIP and compare its SHA-256 to the live pre-change file.

- [ ] **Step 4: Append backup path, file count, hash result, test count, and health result to the iteration record**

Expected: the record explicitly states that the recovery archive predates all V9 application-code changes.

### Task 2: Specify and implement deterministic dual-source state

**Files:**
- Create: `nl2sql/ui_state.py`
- Create: `tests/test_ui_state.py`
- Modify: `app.py`
- Modify: `tests/test_deployment.py`

- [ ] **Step 1: Write failing source-state tests**

Add tests equivalent to:

```python
def test_launcher_default_is_only_used_for_first_initialization():
    state = {}
    initialize_ui_state(state, "official")
    state["data_source_selector"] = "demo"
    apply_source_selection(state)
    initialize_ui_state(state, "official")
    assert state["data_source_setting"] == "demo"

def test_source_can_switch_in_both_directions():
    state = {}
    initialize_ui_state(state, "demo")
    for expected in ("official", "demo"):
        state["data_source_selector"] = expected
        assert apply_source_selection(state) == expected
        assert state["data_source_setting"] == expected

def test_mode_drafts_are_isolated():
    assert mode_key("demo", "query_text") == "demo_query_text"
    assert mode_key("official", "query_text") == "official_query_text"
```

- [ ] **Step 2: Run tests and verify RED**

Run:

```powershell
python -m unittest tests.test_ui_state -v
```

Expected: import failure because `nl2sql.ui_state` does not exist.

- [ ] **Step 3: Implement the pure state helpers**

Implement these contracts:

```python
VALID_DATA_SOURCES = {"demo", "official"}

def normalize_source(value: str) -> str:
    value = str(value).strip().lower()
    return value if value in VALID_DATA_SOURCES else "demo"

def initialize_ui_state(state, default_source: str) -> str:
    default_source = normalize_source(default_source)
    state.setdefault("data_source_setting", default_source)
    state.setdefault("data_source_selector", state["data_source_setting"])
    return state["data_source_setting"]

def apply_source_selection(state) -> str:
    selected = normalize_source(state.get("data_source_selector", "demo"))
    state["data_source_setting"] = selected
    return selected

def mode_key(source: str, name: str) -> str:
    return f"{normalize_source(source)}_{name}"
```

- [ ] **Step 4: Wire state initialization and selector callback into `app.py`**

At the start of `main()`, call `initialize_ui_state(st.session_state, env_default)`. Define `_on_data_source_change()` to call `apply_source_selection(st.session_state)`. The header selector uses `key="data_source_selector"` and this callback. Remove the old right-column `render_data_source_switch()` call. Never assign the environment default after initialization.

- [ ] **Step 5: Run focused tests and verify GREEN**

Run:

```powershell
python -m unittest tests.test_ui_state tests.test_deployment tests.test_app_ui -v
```

Expected: demo→official→demo and official-launcher→demo contracts pass.

### Task 3: Build the shared compact header and consolidate the V9 design system

**Files:**
- Modify: `app.py`
- Modify: `tests/test_app_ui.py`

- [ ] **Step 1: Add failing structural assertions**

Assert that `app.py` contains and `main()` calls `render_app_header`, that the header contains `data_source_selector`, and that the final CSS block contains the variables `--page-bg`, `--card-bg`, `--text-primary`, `--primary`, `--success`, and `--danger`. Assert that the old red send color `#ff4b4b` is absent from the final active send-button rule.

- [ ] **Step 2: Run the focused UI tests and verify RED**

Run:

```powershell
python -m unittest tests.test_app_ui -v
```

Expected: missing header/design-token assertions fail.

- [ ] **Step 3: Implement `render_app_header`**

Render a compact title/subtitle block and place a Streamlit selectbox, normal status indicator, and settings popover in aligned columns. The selector labels are `演示商品库` and `官方赛题库`; the settings popover reuses existing strategy controls and state keys rather than duplicating them.

- [ ] **Step 4: Replace stacked legacy visual overrides with one final V9 CSS section**

Define the approved colors, typography, 14/12/10/9px radius scale, 4/8px spacing scale, light borders, restrained shadow, blue primary button states, focus-visible rules, sticky side panels, and `overflow-x: hidden`. Keep Streamlit selector overrides grouped by component and document why each DOM selector is needed.

- [ ] **Step 5: Make the layout responsive**

Use a 1600px maximum container. At desktop width, render 220–240px / flexible / 260–300px proportions. Below 1440px collapse detailed right content into an expander/popover. Below 1100px let the center fill the width and present inspiration/status as compact sections. Verify that no rule creates a fixed width wider than the viewport.

- [ ] **Step 6: Run UI tests**

Expected: header and token assertions pass while all prior UI contracts remain green.

### Task 4: Change inspiration questions to fill-only behavior

**Files:**
- Modify: `app.py`
- Modify: `tests/test_app_ui.py`

- [ ] **Step 1: Replace the existing direct-send test with failing fill-only tests**

Assert that `render_sidebar` writes the selected text to `mode_key(source_mode, "query_text")`, never writes `pending_question`, and does not invoke either query engine. Assert the sidebar caption says clicking fills the input and requires Send.

- [ ] **Step 2: Run the test and verify RED**

Expected: current `pending_question` implementation violates the new contract.

- [ ] **Step 3: Implement per-mode draft filling**

Pass `source_mode` into the inspiration component. On click, set `st.session_state[mode_key(source_mode, "query_text")] = question` and a one-shot focus flag. Remove automatic submission through `pending_question`. Keep business grouping and add light hover-only styling.

- [ ] **Step 4: Connect both workspaces to their per-mode textarea keys**

Use `demo_query_text` and `official_query_text`; selection in one mode must not overwrite the other. Consume the focus flag with the smallest stable component bridge, and degrade safely if browser focus scripting is unavailable.

- [ ] **Step 5: Verify behavior tests**

Expected: clicking an example changes the draft only; engine mocks have zero calls until Send.

### Task 5: Rebuild stats and query input as the visual center

**Files:**
- Modify: `app.py`
- Modify: `tests/test_app_ui.py`

- [ ] **Step 1: Add failing component-contract tests**

Assert that demo and official stats render through one `render_stats_panel` component with five live items; query workspaces use `st.text_area`; placeholder text starts with `请输入商品问题，例如：`; and send/clear controls are in a single action row.

- [ ] **Step 2: Run UI tests and verify RED**

- [ ] **Step 3: Implement the unified stats panel**

Convert current demo and official metric dictionaries to a common list of `{label, value, icon}` records and render one outer panel with five internal items. Preserve dynamic database and metrics reads; do not hardcode counts or latency.

- [ ] **Step 4: Implement the multi-line query panel**

Use a minimum 84px text area, live length caption, multi-turn and Ctrl+Enter hints, secondary Clear and blue Send buttons. Disable Send for empty input and while a submission flag is true. Clear only the current mode draft and current unsent focus flag.

- [ ] **Step 5: Preserve existing execution paths**

On Send, call the exact existing demo or official query workflow. Do not rename result fields, cache keys, routing metadata, or report-download data.

- [ ] **Step 6: Verify focused tests**

Expected: both modes use the shared input visual structure and existing engine integration tests pass unchanged.

### Task 6: Reorganize result, empty, loading, failure, and SQL-detail states

**Files:**
- Modify: `app.py`
- Modify: `tests/test_app_ui.py`

- [ ] **Step 1: Add failing five-state tests**

Check for separate rendering functions or explicit branches for initial, input, loading, success, and failure. Assert SQL details require a non-empty successful SQL, and download/answer-copy actions appear in the result header function.

- [ ] **Step 2: Run UI tests and verify RED**

- [ ] **Step 3: Implement compact initial and empty-result states**

Initial state displays “开始一次商品查询” plus three draft-filling examples. A successful zero-row result displays “未找到符合条件的商品” and concrete suggestions, without an empty dataframe.

- [ ] **Step 4: Implement loading and failure states**

Use the real streaming stages or current execution flag to show Understanding → SQL → Database → Answer progress. Failure presents the existing error, a suggested query, draft-edit/retry actions, and a collapsed technical detail.

- [ ] **Step 5: Implement the success result hierarchy**

Place answer-copy and report download in the title row. Then render compact user question, natural-language summary, actual table/cards, and live metadata for source, row count, elapsed time, cache, and route.

- [ ] **Step 6: Move SQL details under successful results**

Use one expander titled `查看生成的 SQL、字段解释与执行流程`; inside retain `生成 SQL`, `字段解释`, and `执行信息` tabs plus Copy SQL. Continue using existing explanation and timings functions.

- [ ] **Step 7: Run result tests and existing query tests**

Expected: no large blank result area, no SQL panel before a result, downloads and copy functions remain reachable.

### Task 7: Compact the right status panel and real execution timeline

**Files:**
- Modify: `app.py`
- Modify: `tests/test_app_ui.py`

- [ ] **Step 1: Add failing status/timeline tests**

Assert that the status panel renders a normal key/value list for model, strategy, response, database, cache, turns, and hits; settings live in a popover; no-result timeline shows one compact prompt; completed timeline derives values from `result.timings`.

- [ ] **Step 2: Run UI tests and verify RED**

- [ ] **Step 3: Refactor `render_system_status`**

Preserve existing setting state and controls. Render only true live values and limit pill styling to health/success/cache statuses.

- [ ] **Step 4: Refactor the execution timeline**

Map existing timing keys to user-facing stages. Missing timings display `—`, not invented numbers. During streaming, mark the current stage; after failure, mark the failed stage and retain earlier completed stages.

- [ ] **Step 5: Verify status and timeline tests**

Expected: status is compact in both modes and pre-query timeline has no tall empty card.

### Task 8: Full verification, browser QA, documentation, and iteration record

**Files:**
- Modify: `README.md`
- Modify: `C:/Users/WenQi/Desktop/NL2SQL项目审查与迭代记录（new）(2).md`
- Create: `tmp/ui-qa/*.png` during verification only; delete after recording results.

- [ ] **Step 1: Run the full automated suite and health check**

Run:

```powershell
python -m unittest discover -s tests -q
python scripts/health_check.py
python scripts/validate_official_submission.py output/prediction_test_613.json --report reports/submission_validation_report.json
```

Expected: all tests pass, health is ready, and submission validation has only the already-known placeholder `team_id` blocker.

- [ ] **Step 2: Start the formal UI and test bidirectional switching**

Launch with `启动竞赛系统.bat`, confirm official default, switch to demo, run a demo query, switch back to official, run a cached/local official query, and switch to demo again. Confirm mode-specific examples, stats, drafts, results, and status never cross-contaminate.

- [ ] **Step 3: Test all five states and preserved actions**

Exercise initial, typing, loading, success, empty, and failure displays. Verify example fill-only behavior, Send/Clear, copy answer, copy SQL, report download, SQL tabs, settings, multi-turn count, cache count, and timeline.

- [ ] **Step 4: Visual QA at target viewport sizes**

At 1366×768 and 1920×1080, capture both demo and official modes. Confirm compact header, blue primary action, unified five-item stats, dominant input, no meaningless result whitespace, no horizontal scrollbar, correct sticky behavior, and responsive right-panel treatment.

- [ ] **Step 5: Update README and iteration record**

Document the unified entry behavior, top source selector, fill-only inspiration behavior, responsive layout, final test count, visual viewport checks, switch bug resolution, and backup archive path/hash result.

- [ ] **Step 6: Remove temporary QA images and rerun release-package safety tests**

Run:

```powershell
python -m unittest tests.test_release_package -v
```

Expected: `.env`, QA images, logs, PID files, databases, and draft PDFs remain excluded from release artifacts.
