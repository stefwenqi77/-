# Data And Answer V2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Expand product data to 70 records and make the answer card visually prominent for screenshots.

**Architecture:** Keep `nl2sql/` core behavior intact, extend only answer wording and Streamlit presentation helpers. Rebuild SQLite from the expanded CSV seed data.

**Tech Stack:** Python, SQLite, Streamlit, unittest.

---

### Task 1: Add Red Tests

**Files:**
- Modify: `tests/test_nl2sql.py`
- Modify: `tests/test_app_ui.py`

- [x] Add tests that expect 30 phone records, 20 laptop records, and 20 earphone records.
- [x] Add tests that expect `answer_card_html` to render "智能客服回复", SQL validation metadata, row count, and a `featured-answer` CSS class.
- [x] Run `python -m unittest discover -s tests -v` and verify tests fail before implementation.

### Task 2: Expand Dataset

**Files:**
- Replace: `data/products.csv`
- Create: `docs/数据来源说明.md`

- [x] Replace the small seed dataset with 70 rows.
- [x] Document official/public product-spec references and explain simulated stock/sales fields.

### Task 3: Enhance UI

**Files:**
- Replace: `app.py`
- Modify: `nl2sql/answer.py`

- [x] Add `EXPECTED_DATA_COUNTS`, `database_overview`, and `answer_card_html`.
- [x] Add top-level database overview metrics.
- [x] Replace the plain answer area with a featured answer card.
- [x] Include result count in filter/rank answer text.

### Task 4: Verify

**Files:**
- Generated: `products.db`

- [ ] Run `python init_db.py`.
- [ ] Run `python -m unittest discover -s tests -v`.
- [ ] Run `python -m compileall app.py nl2sql tests`.
- [ ] Run Streamlit app test for page load and a sample query.
