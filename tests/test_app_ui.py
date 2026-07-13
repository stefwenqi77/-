import unittest
import inspect

import app


class AppUITextTests(unittest.TestCase):
    def test_sample_questions_are_readable_chinese(self):
        joined = "\n".join(app.SAMPLE_QUESTIONS)

        self.assertIn("联想 ThinkBook 14+ 的价格是多少？", joined)
        self.assertIn("哪些手机电池容量大于 5000mAh？", joined)
        self.assertIn("有哪些支持降噪的耳机？", joined)
        self.assertNotIn("鐨", joined)
        self.assertNotIn("鍟", joined)

    def test_algorithm_sections_exist(self):
        titles = [step["title"] for step in app.PIPELINE_STEPS]

        self.assertIn("问题分类", titles)
        self.assertIn("表结构匹配", titles)
        self.assertIn("SQL 安全校验", titles)

    def test_answer_card_is_prominent(self):
        html = app.answer_card_html(
            answer="符合条件的手机有：Redmi Note 13 Pro、iQOO Z9。",
            row_count=2,
            from_cache=False,
            sql_safe=True,
        )

        self.assertIn("智能客服回复", html)
        self.assertIn("featured-answer", html)
        self.assertIn("SQL 校验通过", html)
        self.assertIn("返回 2 条", html)

    def test_database_overview_constant_mentions_expanded_scale(self):
        self.assertGreaterEqual(app.EXPECTED_DATA_COUNTS["phone_info"], 30)
        self.assertGreaterEqual(app.EXPECTED_DATA_COUNTS["laptop_info"], 20)
        self.assertGreaterEqual(app.EXPECTED_DATA_COUNTS["earphone_info"], 20)

    def test_multitable_demo_questions_exist(self):
        joined = "\n".join(app.MULTITABLE_QUESTIONS)

        self.assertIn("最近一个月销量最高的手机是哪款？", joined)
        self.assertIn("哪些商品需要补货？", joined)
        self.assertIn("华为商品总销量是多少？", joined)

    def test_query_workspace_appears_before_support_sections(self):
        source = inspect.getsource(app.main)

        self.assertLess(source.index("render_chat_workspace"), source.index("render_data_overview"))
        self.assertLess(source.index("render_chat_workspace"), source.index("render_algorithm_notes"))

    def test_answer_is_rendered_before_result_table(self):
        source = inspect.getsource(app.render_query_result)

        self.assertLess(source.index("answer_card_html"), source.index("st.dataframe(result.rows"))

    def test_deepseek_mode_controls_exist(self):
        source = inspect.getsource(app)

        self.assertIn("DeepSeek 智能模式", source)
        self.assertIn("DeepSeek 优先", source)
        self.assertIn("规则优先", source)
        self.assertIn("build_llm_client", source)
        self.assertIn("llm_strategy", source)

    def test_streamlit_deepseek_mode_uses_fast_model_and_polished_answer(self):
        source = inspect.getsource(app)

        self.assertIn("INTERACTIVE_DEEPSEEK_MODEL", source)
        self.assertIn("deepseek-v4-flash", source)
        self.assertIn("answer_mode", source)
        self.assertIn("极速回答（推荐）", source)
        self.assertIn("llm_polish=bool(llm_client and enable_llm and answer_mode == \"polished\")", source)

    def test_streamlit_reuses_query_cache_between_reruns(self):
        source = inspect.getsource(app.run_query)

        self.assertIn("query_cache", source)
        self.assertIn("st.session_state", source)
        self.assertIn("cache_key", source)

    def test_latency_metrics_are_rendered_in_answer_card(self):
        html = app.answer_card_html(
            answer="推荐 Redmi Note 13 Pro。",
            row_count=1,
            from_cache=False,
            sql_safe=True,
            elapsed_ms=180,
        )

        self.assertIn("耗时 180 ms", html)
        self.assertIn("SQL 校验通过", html)

    def test_streaming_visual_progress_is_defined(self):
        source = inspect.getsource(app)

        self.assertIn("ask_stream", source)
        self.assertIn("_process_chat_query", source)
        self.assertIn("正在识别问题意图", source)
        self.assertIn("正在生成 SQL", source)
        self.assertIn("streaming", source)

    def test_v5_evaluation_and_sql_explanation_sections_exist(self):
        source = inspect.getsource(app)

        self.assertIn("render_v5_evaluation_center", source)
        self.assertIn("SQL 解释", source)
        self.assertIn("评测中心", source)
        self.assertIn("阶段耗时", source)

    def test_v68_layout_has_dashboard_console_sections(self):
        source = inspect.getsource(app)

        self.assertIn("render_technical_panel", source)
        self.assertIn("render_data_badges", source)
        self.assertIn("V6.9 clean course-design dashboard refresh", source)
        self.assertIn("qa-console-card", source)
        self.assertIn("result-console-card", source)
        self.assertIn("right-status-shell", source)
        self.assertIn("product-card-main", source)
        self.assertIn("stock-pill", source)
        self.assertIn("技术流程时间线", source)
        self.assertIn("status-badge", source)

    def test_sidebar_samples_fill_draft_without_direct_send(self):
        source = inspect.getsource(app.render_sidebar)

        self.assertIn("灵感问题", source)
        self.assertIn("SIDEBAR_QUESTION_GROUPS", source)
        self.assertIn("sidebar-group-title", source)
        self.assertIn("select_example_question", source)
        self.assertIn("填入输入框", source)
        self.assertNotIn("pending_question", source)
        self.assertNotIn("st.sidebar.radio(\"示例问题\"", source)
        self.assertNotIn("发送选中问题", source)

    def test_dashboard_ui_sections_exist(self):
        source = inspect.getsource(app)

        self.assertIn("chat-empty-state", source)
        self.assertIn("TECH_TIMELINE_STEPS", source)
        self.assertIn("mode-tags", source)
        self.assertIn("价格查询", source)
        self.assertIn("库存查询", source)
        self.assertIn("推荐查询", source)

    def test_chat_report_export_exists(self):
        source = inspect.getsource(app)

        self.assertIn("build_chat_export_markdown", source)
        self.assertIn("render_chat_export_tools", source)
        self.assertIn("download_button", source)
        self.assertIn("NL2SQL查询报告.md", source)


    def test_chat_history_uses_content_height_container_without_blank_space(self):
        source = inspect.getsource(app.render_chat_workspace)

        self.assertIn("chat-scroll-shell", source)
        self.assertIn("chat_container = st.container()", source)
        self.assertNotIn("height=520", source)
        self.assertLess(source.index("render_result_header"), source.index("chat_container = st.container()"))

    def test_official_data_source_mode_is_wired_into_dashboard(self):
        source = inspect.getsource(app)
        main_source = inspect.getsource(app.main)

        self.assertIn("OFFICIAL_QUESTION_GROUPS", source)
        self.assertIn("render_app_header", main_source)
        self.assertIn("render_official_workspace", main_source)
        self.assertIn("render_official_badges", main_source)
        self.assertIn("OfficialDeepSeekGenerator", source)

    def test_official_dashboard_uses_hybrid_planner_and_dynamic_metrics(self):
        engine_source = inspect.getsource(app.build_official_engine)
        badge_source = inspect.getsource(app.render_official_badges)
        self.assertIn("HybridOfficialSQLPlanner", engine_source)
        self.assertIn("load_official_metrics", badge_source)
        self.assertNotIn('flash_p50 = "2.0s"', badge_source)
        self.assertNotIn('flash_p95 = "4.7s"', badge_source)

    def test_app_supports_official_default_from_launcher_environment(self):
        main_source = inspect.getsource(app.main)
        self.assertIn("NL2SQL_DEFAULT_DATA_SOURCE", main_source)

    def test_main_uses_bidirectional_data_source_state_helpers(self):
        main_source = inspect.getsource(app.main)
        self.assertIn("initialize_ui_state", main_source)
        self.assertIn("data_source_selector", inspect.getsource(app.render_app_header))
        self.assertIn("_on_data_source_change", inspect.getsource(app.render_app_header))
        self.assertNotIn("render_data_source_switch", main_source)

    def test_source_change_callback_updates_canonical_mode(self):
        callback_source = inspect.getsource(app._on_data_source_change)
        self.assertIn("apply_source_selection", callback_source)

    def test_llm_setting_is_initialized_before_header_widget(self):
        main_source = inspect.getsource(app.main)
        initialization = 'setdefault("enable_llm_setting"'
        self.assertIn(initialization, main_source)
        self.assertLess(main_source.index(initialization), main_source.index("render_app_header"))
        self.assertNotIn('st.session_state["enable_llm_setting"] = True', main_source)

    def test_v9_header_and_design_tokens_are_defined(self):
        css_source = inspect.getsource(app.load_css)
        header_source = inspect.getsource(app.render_app_header)
        for token in (
            "--page-bg",
            "--card-bg",
            "--text-primary",
            "--primary",
            "--success",
            "--danger",
        ):
            self.assertIn(token, css_source)
        self.assertIn("app-header-copy", header_source)
        self.assertIn("header-health", header_source)
        self.assertIn("st.selectbox", header_source)

    def test_v9_css_has_required_responsive_breakpoints(self):
        css_source = inspect.getsource(app.load_css)
        self.assertIn("@media (max-width: 1440px)", css_source)
        self.assertIn("@media (max-width: 1100px)", css_source)
        self.assertIn("overflow-x: hidden", css_source)

    def test_wide_layout_keeps_right_panel_and_header_is_compact(self):
        css_source = inspect.getsource(app.load_css)
        header_source = inspect.getsource(app.render_app_header)
        self.assertIn(":has(.right-status-shell)", css_source)
        self.assertNotIn('st.popover("运行详情")', header_source)
        self.assertNotIn("render_runtime_summary", header_source)
        self.assertIn("@media (max-width: 900px)", css_source)
        collapse_rule = css_source.index(":has(.right-status-shell)")
        mobile_rule = css_source.rfind("@media (max-width: 900px)", 0, collapse_rule)
        self.assertGreaterEqual(mobile_rule, 0)
        self.assertIn("button:disabled", css_source)
        self.assertIn("#bfdbfe", css_source)

    def test_v91_removes_duplicate_hero_and_uses_full_width_content(self):
        main_source = inspect.getsource(app.main)
        css_source = inspect.getsource(app.load_css)
        self.assertNotIn("render_hero(st", main_source)
        self.assertIn("max-width: none", css_source)

    def test_workspace_header_does_not_render_status_capsules(self):
        for renderer in (app.render_chat_workspace, app.render_official_workspace):
            source = inspect.getsource(renderer)
            self.assertNotIn("workspace-stats", source)

    def test_v91_primary_form_button_is_blue_and_result_is_not_rendered_twice(self):
        css_source = inspect.getsource(app.load_css)
        finalize_source = inspect.getsource(app._finalize_chat_response)
        self.assertIn("stBaseButton-primaryFormSubmit", css_source)
        self.assertIn("#2f6fed", css_source)
        self.assertNotIn("st.expander", finalize_source)
        self.assertIn('"timings": getattr(result, "timings", {})', finalize_source)

    def test_runtime_summary_has_html_escaping_dependency(self):
        source = inspect.getsource(app.render_runtime_summary)
        self.assertIn("escape(model)", source)
        self.assertNotIn("html.escape", source)

    def test_header_reserves_enough_width_for_single_line_actions(self):
        source = inspect.getsource(app.render_app_header)
        self.assertIn("[0.60, 0.20, 0.20]", source)
        css_source = inspect.getsource(app.load_css)
        self.assertIn('[data-testid="stPopover"] button p', css_source)

    def test_both_modes_use_one_five_item_stats_panel(self):
        demo_source = inspect.getsource(app.render_data_badges)
        official_source = inspect.getsource(app.render_official_badges)
        panel_source = inspect.getsource(app.render_stats_panel)
        html_source = inspect.getsource(app.build_stats_panel_html)
        self.assertIn("render_stats_panel", demo_source)
        self.assertIn("render_stats_panel", official_source)
        self.assertIn("len(items) != 5", panel_source)
        self.assertIn("stats-panel", html_source)
        self.assertIn("stat-item", html_source)

    def test_stats_panel_html_is_not_interpreted_as_markdown_code(self):
        html = app.build_stats_panel_html(
            [(f"指标{i}", i, "◇") for i in range(5)]
        )
        self.assertEqual(5, html.count('class="stat-item"'))
        self.assertNotIn("\n        <div", html)
        self.assertTrue(html.startswith('<div class="stats-panel">'))

    def test_official_support_panels_receive_current_result_explicitly(self):
        support_signature = inspect.signature(app.render_official_support_panels)
        main_source = inspect.getsource(app.main)
        support_source = inspect.getsource(app.render_official_support_panels)
        self.assertIn("result", support_signature.parameters)
        self.assertIn("render_official_support_panels(st, result)", main_source)
        self.assertNotIn("if db_path:", support_source)

    def test_both_query_workspaces_use_multiline_input_and_action_hints(self):
        demo_source = inspect.getsource(app.render_chat_workspace)
        official_source = inspect.getsource(app.render_official_workspace)
        for source in (demo_source, official_source):
            self.assertIn("st.text_area", source)
            self.assertIn("Ctrl + Enter", source)
            self.assertIn("支持多轮追问", source)
            self.assertIn("type=\"primary\"", source)

    def test_result_area_has_compact_initial_empty_and_failure_states(self):
        self.assertIn("开始一次商品查询", inspect.getsource(app.render_initial_query_state))
        self.assertIn("未找到符合条件的商品", inspect.getsource(app.render_empty_result_state))
        self.assertIn("查询未完成", inspect.getsource(app.render_query_failure_state))
        for source in (
            inspect.getsource(app.render_chat_workspace),
            inspect.getsource(app.render_official_workspace),
        ):
            self.assertIn("render_initial_query_state", source)
            self.assertNotIn("height=520", source)

    def test_result_header_contains_actions_and_sql_follows_success(self):
        header_source = inspect.getsource(app.render_result_header)
        self.assertIn("复制答案", header_source)
        self.assertIn("download_button", header_source)
        demo_source = inspect.getsource(app.render_chat_workspace)
        official_source = inspect.getsource(app.render_official_workspace)
        self.assertIn("查看生成的 SQL、字段解释与执行流程", demo_source)
        self.assertIn("查看生成的 SQL、字段解释与执行流程", official_source)

    def test_system_status_is_compact_key_value_list_and_settings_are_in_header(self):
        status_source = inspect.getsource(app.render_system_status)
        header_source = inspect.getsource(app.render_app_header)
        for label in ("模型", "查询策略", "响应模式", "数据库", "缓存状态", "查询轮数"):
            self.assertIn(label, status_source)
        self.assertIn("status-kv-list", status_source)
        self.assertNotIn("mode-tags system-mode-tags", status_source)
        self.assertIn('st.popover("设置")', header_source)
        self.assertIn("render_strategy_settings", header_source)

    def test_timeline_is_compact_before_query_and_uses_real_timings_after_query(self):
        source = inspect.getsource(app.render_technical_panel)
        self.assertIn("查询完成后，这里将展示", source)
        self.assertIn("result.timings", source)
        self.assertIn("timeline_steps", source)
        self.assertNotIn("35 ms", source)
    def test_smart_mode_controls_are_in_system_status_panel(self):
        status_source = inspect.getsource(app.render_system_status)
        header_source = inspect.getsource(app.render_app_header)
        settings_source = inspect.getsource(app.render_strategy_settings)
        sidebar_source = inspect.getsource(app.render_sidebar)
        main_source = inspect.getsource(app.main)

        self.assertIn("system-status-card", status_source)
        self.assertIn("right-status-shell", status_source)
        self.assertIn("设置", header_source)
        self.assertIn("DeepSeek 智能模式", settings_source)
        self.assertIn("render_system_status", main_source)
        self.assertIn("read_mode_settings", main_source)
        self.assertNotIn("render_top_mode_bar", main_source)
        self.assertNotIn("智能模式", sidebar_source)
        self.assertNotIn("DeepSeek 智能模式", sidebar_source)


if __name__ == "__main__":
    unittest.main()
