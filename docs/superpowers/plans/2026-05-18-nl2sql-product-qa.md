# NL2SQL Product QA Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable SQLite-backed Chinese NL2SQL product question answering demo with report materials.

**Architecture:** Implement a small Python package with focused modules for schema metadata, parsing, SQL validation, database access, and answer formatting. Provide a Streamlit UI that shows the algorithm pipeline required by the course assignment.

**Tech Stack:** Python standard library, SQLite, Streamlit, unittest.

---

### Task 1: Core NL2SQL Behavior

**Files:**
- Create: `tests/test_nl2sql.py`
- Create: `nl2sql/schema.py`
- Create: `nl2sql/parser.py`
- Create: `nl2sql/validator.py`
- Create: `nl2sql/answer.py`
- Create: `nl2sql/engine.py`

- [ ] Write tests for table matching, question classification, SQL generation, SQL validation, and answer formatting.
- [ ] Run `python -m unittest discover -s tests -v` and verify the tests fail because the implementation does not exist yet.
- [ ] Implement the smallest parser and generator that satisfies the tests.
- [ ] Re-run the unittest command and verify it passes.

### Task 2: Database and Seed Data

**Files:**
- Create: `schema.sql`
- Create: `init_db.py`
- Create: `data/products.csv`
- Create: `nl2sql/database.py`

- [ ] Add SQLite schema for `phone_info`, `laptop_info`, and `earphone_info`.
- [ ] Add deterministic seed data.
- [ ] Implement database initialization and query execution.
- [ ] Add tests that initialize a temporary database and execute generated SQL.

### Task 3: Streamlit Demo

**Files:**
- Create: `app.py`
- Create: `requirements.txt`

- [ ] Build a single-page Streamlit interface.
- [ ] Show user question, question type, matched table, generated SQL, query result, and final answer.
- [ ] Include sample questions in the sidebar.

### Task 4: Course Report and README

**Files:**
- Create: `README.md`
- Create: `docs/算法说明报告.md`
- Create: `docs/测试用例.md`

- [ ] Explain project goal, modules, data structures, algorithm flow, complexity, and error cases.
- [ ] Add run commands for database initialization, tests, and Streamlit.
- [ ] Add screenshot guidance for the final submission.
