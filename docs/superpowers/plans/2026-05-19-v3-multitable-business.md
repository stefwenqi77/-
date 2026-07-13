# V3 Multitable Business Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add sales-report and inventory-status tables with safe multitable NL2SQL demo queries.

**Architecture:** Keep the rule-template engine. Add new CSV seed files loaded by `initialize_database`, extend parser query types, and add explicit SQL templates in the engine for the new business questions.

**Tech Stack:** Python, SQLite, Streamlit, unittest.

---

### Task 1: Red Tests

**Files:**
- Modify: `tests/test_nl2sql.py`
- Modify: `tests/test_app_ui.py`

- [x] Add tests expecting `sales_report` and `inventory` rows.
- [x] Add tests for recent sales ranking, inventory low-stock query, restock query, brand total sales, and hot-low-stock query.
- [x] Add UI tests expecting multitable demo questions.
- [x] Run tests and verify failures before implementation.

### Task 2: Database Expansion

**Files:**
- Modify: `schema.sql`
- Create: `data/sales_report.csv`
- Create: `data/inventory.csv`
- Modify: `nl2sql/database.py`

- [ ] Add table definitions and indexes.
- [ ] Load deterministic sales and inventory rows.

### Task 3: Parser and Engine

**Files:**
- Modify: `nl2sql/schema.py`
- Modify: `nl2sql/parser.py`
- Modify: `nl2sql/engine.py`
- Modify: `nl2sql/answer.py`

- [ ] Add clean UTF-8 keywords and aliases.
- [ ] Add query types and SQL builders.
- [ ] Add answer text for multitable results.

### Task 4: UI and Docs

**Files:**
- Modify: `app.py`
- Modify: `README.md`
- Modify: `docs/算法说明报告.md`
- Modify: `docs/项目交接摘要.md`

- [ ] Add multitable demo samples and overview text.
- [ ] Update docs with V3 capabilities.

### Task 5: Verify and Sync

- [ ] Rebuild database.
- [ ] Run unittest, compileall, and Streamlit app test.
- [ ] Sync verified files to Desktop project.
