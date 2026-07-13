# Streamlit UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the mojibake Streamlit interface with a polished, screenshot-ready Chinese NL2SQL dashboard.

**Architecture:** Keep `nl2sql/` unchanged and redesign `app.py` as a presentation layer that calls `ProductQAEngine`. Add a small UI regression test that imports constants from `app.py` and verifies Chinese text remains readable.

**Tech Stack:** Python, Streamlit, unittest.

---

### Task 1: UI Text Regression Test

**Files:**
- Create: `tests/test_app_ui.py`
- Modify: `app.py`

- [x] **Step 1: Write the failing test**

```python
import unittest

import app


class AppUITextTests(unittest.TestCase):
    def test_sample_questions_are_readable_chinese(self):
        joined = "\n".join(app.SAMPLE_QUESTIONS)
        self.assertIn("联想 ThinkBook 14+ 的价格是多少？", joined)
        self.assertIn("哪些手机电池容量大于 5000mAh？", joined)
        self.assertNotIn("鐨", joined)

    def test_algorithm_sections_exist(self):
        self.assertIn("问题分类", app.PIPELINE_STEPS[0]["title"])
        self.assertIn("SQL 安全校验", [step["title"] for step in app.PIPELINE_STEPS])
```

- [x] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_app_ui -v`

Expected: FAIL or ERROR because current `app.py` contains mojibake text.

- [ ] **Step 3: Rewrite the Streamlit app**

Implement a polished `app.py` with readable Chinese constants, CSS cards, sidebar samples, query panel, pipeline cards, SQL block, result table, answer card, and algorithm notes.

- [ ] **Step 4: Run UI and core tests**

Run: `python -m unittest discover -s tests -v`

Expected: all tests pass.

- [ ] **Step 5: Compile and launch-check**

Run: `python -m compileall app.py nl2sql tests`

Expected: compile succeeds.
