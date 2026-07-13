import unittest

from nl2sql.ui_state import (
    apply_source_selection,
    fill_query_draft,
    initialize_ui_state,
    mode_key,
    normalize_source,
    persist_query_draft,
    prepare_query_draft,
    query_widget_key,
    select_example_question,
)


class UIStateTests(unittest.TestCase):
    def test_launcher_default_is_only_used_for_first_initialization(self):
        state = {}
        initialize_ui_state(state, "official")
        state["data_source_selector"] = "demo"
        apply_source_selection(state)
        initialize_ui_state(state, "official")
        self.assertEqual("demo", state["data_source_setting"])
        self.assertEqual("demo", state["data_source_selector"])

    def test_source_can_switch_in_both_directions(self):
        state = {}
        initialize_ui_state(state, "demo")
        for expected in ("official", "demo"):
            state["data_source_selector"] = expected
            self.assertEqual(expected, apply_source_selection(state))
            self.assertEqual(expected, state["data_source_setting"])

    def test_mode_drafts_and_results_have_isolated_keys(self):
        self.assertEqual("demo_query_text", mode_key("demo", "query_text"))
        self.assertEqual("official_query_text", mode_key("official", "query_text"))
        self.assertEqual("demo_last_result", mode_key("demo", "last_result"))
        self.assertEqual("official_last_result", mode_key("official", "last_result"))

    def test_invalid_source_falls_back_to_demo(self):
        self.assertEqual("demo", normalize_source("unexpected"))
        self.assertEqual("official", normalize_source(" OFFICIAL "))

    def test_inspiration_question_only_fills_current_mode_draft(self):
        state = {"official_query_text": "保留官方草稿"}
        fill_query_draft(state, "demo", "价格低于3000元的手机有哪些？")
        self.assertEqual("价格低于3000元的手机有哪些？", state["demo_query_text"])
        self.assertEqual("保留官方草稿", state["official_query_text"])
        self.assertTrue(state["demo_focus_query"])
        self.assertNotIn("pending_question", state)

    def test_draft_survives_when_inactive_widget_key_is_removed(self):
        state = {}
        fill_query_draft(state, "demo", "draft one")
        self.assertEqual("_demo_query_text_0", query_widget_key("demo"))
        state.pop("_demo_query_text_0")
        prepare_query_draft(state, "demo")
        self.assertEqual("draft one", state["_demo_query_text_0"])

        state["_demo_query_text_0"] = "draft two"
        persist_query_draft(state, "demo")
        self.assertEqual("draft two", state["demo_query_text"])

    def test_each_example_selection_rotates_widget_key_after_form_clear(self):
        state = {}
        select_example_question(state, "demo", "first question")
        first_key = query_widget_key("demo", 1)
        self.assertEqual("first question", state[first_key])

        state[first_key] = ""
        select_example_question(state, "demo", "second question")
        second_key = query_widget_key("demo", 2)
        self.assertNotEqual(first_key, second_key)
        self.assertEqual("second question", state[second_key])
        self.assertEqual("second question", state["demo_query_text"])


if __name__ == "__main__":
    unittest.main()
