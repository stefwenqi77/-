import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext, ttk

from nl2sql.conversation import ConversationHistory, ConversationTurn
from nl2sql.database import DEFAULT_DB_PATH, initialize_database
from nl2sql.engine import ProductQAEngine

C_PRIMARY = "#4F46E5"
C_PRIMARY_HOVER = "#4338CA"
C_PRIMARY_LIGHT = "#EEF2FF"
C_BG = "#F1F5F9"
C_SIDEBAR = "#1E293B"
C_SIDEBAR_HOVER = "#334155"
C_SURFACE = "#FFFFFF"
C_TEXT = "#1E293B"
C_TEXT_SECONDARY = "#64748B"
C_BORDER = "#E2E8F0"
C_SUCCESS = "#059669"
C_SUCCESS_BG = "#ECFDF5"
C_WARNING = "#D97706"
C_WARNING_BG = "#FFFBEB"
C_ERROR = "#DC2626"
C_ERROR_BG = "#FEF2F2"

SAMPLE_QUESTIONS = [
    ("\U0001f4b0", "联想 ThinkBook 14+ 的价格是多少？"),
    ("\U0001f4e6", "AirPods Pro 2 还有库存吗？"),
    ("\U0001f50b", "哪些手机电池容量大于 5000mAh？"),
    ("\U0001f3f7", "价格低于 3000 元的手机有哪些？"),
    ("\U0001f4ca", "一共有多少款手机？"),
    ("\U0001f48e", "最贵的笔记本电脑价格是多少？"),
    ("\U0001f3c6", "销量最高的手机有哪些？"),
    ("\U0001f3a7", "3000以内、有降噪、续航大于7小时的耳机"),
    ("⏱", "4000以下、电池大于4500mAh的手机"),
]

FONT_SANS = ("Microsoft YaHei UI", 10)
FONT_SANS_SM = ("Microsoft YaHei UI", 9)
FONT_SANS_BOLD = ("Microsoft YaHei UI", 10, "bold")
FONT_TITLE = ("Microsoft YaHei UI", 16, "bold")
FONT_CODE = ("Cascadia Mono", 10)


class ProductQAApp:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title("NL2SQL 商品问答系统")
        self.root.geometry("1180x720")
        self.root.minsize(980, 600)
        self.root.configure(bg=C_BG)

        self._setup_styles()
        self._build_ui()

        db_path = ensure_database()
        self.engine = ProductQAEngine(db_path)
        self.history = ConversationHistory(max_turns=20)
        self._set_status(f"数据库已连接  ·  {db_path.name}")

        self.root.after(50, lambda: self._fill_question(SAMPLE_QUESTIONS[0][1]))

    def _setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TButton", font=FONT_SANS, padding=6)
        style.configure("TEntry", padding=6)
        style.configure("Treeview", font=FONT_SANS_SM, rowheight=26)
        style.configure("Treeview.Heading", font=FONT_SANS_BOLD)

    def _build_ui(self):
        self.root.columnconfigure(0, weight=0)
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)
        self._build_sidebar()
        self._build_main()

    def _build_sidebar(self):
        sidebar = tk.Frame(self.root, bg=C_SIDEBAR, width=340)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)
        sidebar.columnconfigure(0, weight=1)
        sidebar.rowconfigure(5, weight=1)
        sidebar.rowconfigure(6, weight=0)

        header = tk.Frame(sidebar, bg=C_SIDEBAR, padx=20, pady=14)
        header.grid(row=0, column=0, sticky="ew")
        tk.Label(
            header, text="NL2SQL 商品问答", font=FONT_TITLE,
            bg=C_SIDEBAR, fg="#F1F5F9",
        ).pack(anchor="w")
        tk.Label(
            header,
            text="中文问题 -> 表匹配 -> SQL 生成\n安全校验 -> 查询 -> 自然语言回答",
            font=("Microsoft YaHei UI", 8), bg=C_SIDEBAR, fg="#94A3B8", justify="left",
        ).pack(anchor="w", pady=4)

        tk.Frame(sidebar, bg="#334155", height=1).grid(row=1, column=0, sticky="ew", padx=16, pady=7)

        tk.Label(
            sidebar, text="示例问题（点击直接查询）", font=FONT_SANS_BOLD,
            bg=C_SIDEBAR, fg="#CBD5E1", anchor="w",
        ).grid(row=2, column=0, sticky="ew", padx=16, pady=5)

        for icon, question in SAMPLE_QUESTIONS:
            self._make_sample_btn(sidebar, icon, question)

        tk.Frame(sidebar, bg="#334155", height=1).grid(row=4, column=0, sticky="ew", padx=16, pady=9)

        input_section = tk.Frame(sidebar, bg=C_SIDEBAR, padx=16)
        input_section.grid(row=5, column=0, sticky="ew")
        tk.Label(
            input_section, text="输入你的问题", font=FONT_SANS_BOLD,
            bg=C_SIDEBAR, fg="#CBD5E1",
        ).pack(anchor="w", pady=2)

        self.question_var = tk.StringVar()
        self.question_entry = tk.Entry(
            input_section, textvariable=self.question_var,
            font=("Microsoft YaHei UI", 11), bg="#334155", fg="#F1F5F9",
            insertbackground="#F1F5F9", relief="flat",
        )
        self.question_entry.pack(fill="x", ipady=6, ipadx=8)
        self.question_entry.bind("<Return>", lambda _: self._do_query())
        self.question_entry.configure(
            highlightbackground="#475569", highlightcolor="#4F46E5", highlightthickness=1
        )

        self.query_btn = tk.Button(
            input_section, text="生成 SQL 并查询",
            font=("Microsoft YaHei UI", 11, "bold"),
            bg=C_PRIMARY, fg="#FFFFFF", activebackground=C_PRIMARY_HOVER,
            activeforeground="#FFFFFF", relief="flat",
            cursor="hand2", padx=20, pady=8,
            command=self._do_query,
        )
        self.query_btn.pack(fill="x", pady=(12, 4))
        self._bind_hover(self.query_btn, C_PRIMARY, C_PRIMARY_HOVER)

        # 追问提示 + 重置按钮
        self.narrow_frame = tk.Frame(input_section, bg=C_SIDEBAR)
        self.narrow_frame.pack(fill="x")
        self.narrow_label = tk.Label(
            self.narrow_frame, text="",
            font=("Microsoft YaHei UI", 8), bg=C_SIDEBAR, fg="#D97706",
        )
        self.reset_btn = tk.Button(
            self.narrow_frame, text="重置", font=("Microsoft YaHei UI", 8),
            bg="#334155", fg="#94A3B8", activebackground="#475569",
            activeforeground="#E2E8F0", relief="flat", cursor="hand2",
            command=self._reset_conversation, padx=8,
        )

        bottom = tk.Frame(sidebar, bg="#0F172A", padx=20, pady=10)
        bottom.grid(row=6, column=0, sticky="ew")
        self.status_var = tk.StringVar(value="就绪")
        self.status_dot = tk.Label(bottom, text="*", font=("", 8), bg="#0F172A", fg=C_SUCCESS)
        self.status_dot.pack(side="left", padx=3)
        tk.Label(
            bottom, textvariable=self.status_var, font=("Microsoft YaHei UI", 8),
            bg="#0F172A", fg="#94A3B8",
        ).pack(side="left")

    def _make_sample_btn(self, parent, icon, text):
        btn = tk.Frame(parent, bg=C_SIDEBAR, padx=16, pady=2, cursor="hand2")
        btn.grid(sticky="ew")
        inner = tk.Frame(btn, bg=C_SIDEBAR, padx=10, pady=6,
                         highlightbackground="#334155", highlightthickness=1)
        inner.pack(fill="x")
        tk.Label(inner, text=f"{icon}  {text}", font=FONT_SANS_SM,
                 bg=C_SIDEBAR, fg="#94A3B8", anchor="w",
                 wraplength=280, justify="left").pack(fill="x")

        def on_enter(e, f=inner):
            f.configure(bg=C_SIDEBAR_HOVER, highlightbackground="#4F46E5")
            for child in f.winfo_children():
                child.configure(bg=C_SIDEBAR_HOVER, fg="#E2E8F0")

        def on_leave(e, f=inner):
            f.configure(bg=C_SIDEBAR, highlightbackground="#334155")
            for child in f.winfo_children():
                child.configure(bg=C_SIDEBAR, fg="#94A3B8")

        def on_click(e, q=text):
            self._fill_question(q)

        for w in (btn, inner) + tuple(inner.winfo_children()):
            w.bind("<Enter>", on_enter)
            w.bind("<Leave>", on_leave)
            w.bind("<Button-1>", on_click)

    def _build_main(self):
        main = tk.Frame(self.root, bg=C_BG, padx=18, pady=14)
        main.grid(row=0, column=1, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(2, weight=1)

        # ---- 解析信息 ----
        self.parse_frame = tk.Frame(main, bg=C_SURFACE,
                                    highlightbackground=C_BORDER, highlightthickness=1)
        self.parse_frame.grid(row=0, column=0, sticky="ew", pady=5)
        self.parse_labels = {}
        specs = [
            ("问题分类", "filter"),
            ("匹配表", "phone_info"),
            ("匹配字段", "price"),
            ("缓存命中", "否"),
        ]
        for i, (label, default) in enumerate(specs):
            col_frame = tk.Frame(self.parse_frame, bg=C_SURFACE, padx=16, pady=12)
            col_frame.grid(row=0, column=i, sticky="nsew")
            self.parse_frame.columnconfigure(i, weight=1)
            tk.Label(col_frame, text=label, font=("Microsoft YaHei UI", 8),
                     bg=C_SURFACE, fg=C_TEXT_SECONDARY).pack(anchor="w")
            val = tk.Label(col_frame, text=default, font=("Microsoft YaHei UI", 12, "bold"),
                           bg=C_SURFACE, fg=C_TEXT)
            val.pack(anchor="w", pady=1)
            self.parse_labels[label] = val
            if i < 3:
                tk.Frame(self.parse_frame, bg=C_BORDER, width=1).grid(
                    row=0, column=i, sticky="nse", padx=60)

        # ---- SQL 卡片 ----
        sql_card = tk.Frame(main, bg=C_SURFACE,
                            highlightbackground=C_BORDER, highlightthickness=1)
        sql_card.grid(row=1, column=0, sticky="ew", pady=5)
        sql_card.columnconfigure(0, weight=1)
        header_bar = tk.Frame(sql_card, bg=C_PRIMARY_LIGHT, padx=14, pady=8)
        header_bar.grid(row=0, column=0, sticky="ew")
        tk.Label(header_bar, text="生成 SQL", font=FONT_SANS_BOLD,
                 bg=C_PRIMARY_LIGHT, fg=C_PRIMARY).pack(side="left")
        self.sql_text = scrolledtext.ScrolledText(
            sql_card, height=3, font=FONT_CODE, wrap="none", state="disabled",
            bg="#F8FAFC", fg="#334155", relief="flat", padx=14, pady=10,
        )
        self.sql_text.grid(row=1, column=0, sticky="ew")

        # ---- 结果表格 ----
        result_card = tk.Frame(main, bg=C_SURFACE,
                               highlightbackground=C_BORDER, highlightthickness=1)
        result_card.grid(row=2, column=0, sticky="nsew", pady=5)
        result_card.columnconfigure(0, weight=1)
        result_card.rowconfigure(1, weight=1)
        bar = tk.Frame(result_card, bg=C_PRIMARY_LIGHT, padx=14, pady=8)
        bar.grid(row=0, column=0, sticky="ew")
        tk.Label(bar, text="查询结果", font=FONT_SANS_BOLD,
                 bg=C_PRIMARY_LIGHT, fg=C_PRIMARY).pack(side="left")

        tree_container = tk.Frame(result_card, bg=C_SURFACE)
        tree_container.grid(row=1, column=0, sticky="nsew", padx=2, pady=1)
        tree_container.columnconfigure(0, weight=1)
        tree_container.rowconfigure(0, weight=1)
        self.result_tree = ttk.Treeview(tree_container, show="headings", height=5)
        self.result_tree.grid(row=0, column=0, sticky="nsew")
        sb = ttk.Scrollbar(tree_container, orient="vertical", command=self.result_tree.yview)
        sb.grid(row=0, column=1, sticky="ns")
        self.result_tree.configure(yscrollcommand=sb.set)

        # ---- 自然语言回答 ----
        answer_card = tk.Frame(main, bg=C_SURFACE,
                               highlightbackground=C_BORDER, highlightthickness=1)
        answer_card.grid(row=3, column=0, sticky="ew")
        answer_card.columnconfigure(0, weight=1)
        ans_bar = tk.Frame(answer_card, bg=C_SUCCESS_BG, padx=14, pady=8)
        ans_bar.grid(row=0, column=0, sticky="ew")
        tk.Label(ans_bar, text="自然语言回复", font=FONT_SANS_BOLD,
                 bg=C_SUCCESS_BG, fg=C_SUCCESS).pack(side="left")
        self.answer_var = tk.StringVar(value="点击左侧示例问题或输入问题后按回车开始查询")
        self.answer_label = tk.Label(
            answer_card, textvariable=self.answer_var,
            font=("Microsoft YaHei UI", 11), bg=C_SURFACE, fg=C_TEXT,
            anchor="w", justify="left", wraplength=650, padx=16, pady=12,
        )
        self.answer_label.grid(row=1, column=0, sticky="ew")

    def _fill_question(self, question):
        self.question_var.set(question)
        self._do_query()

    def _set_status(self, msg):
        self.status_var.set(msg)

    def _reset_conversation(self):
        self.history.clear()
        self.narrow_label.configure(text="")
        self.reset_btn.pack_forget()
        self.query_btn.configure(text="生成 SQL 并查询")
        self.question_entry.configure(highlightcolor="#4F46E5")
        self._set_status("已重置追问链")

    def _update_narrow_indicator(self):
        last = self.history.last_turn
        if last and getattr(last, "is_narrowable", False):
            n = len(last.result_models) if last.result_models else 0
            cond_count = len(last.active_conditions) if last.active_conditions else 0
            self.narrow_label.configure(
                text=f"当前结果 {n} 件 | 条件 {cond_count} 个 | 可继续追问缩窄"
            )
            self.narrow_label.pack(side="left")
            self.reset_btn.configure(text="重置")
            self.reset_btn.pack(side="right")
            self.query_btn.configure(text="缩小范围")
            self.question_entry.configure(highlightcolor="#D97706")
        else:
            self.narrow_label.configure(text="")
            self.narrow_label.pack_forget()
            self.reset_btn.pack_forget()
            self.query_btn.configure(text="生成 SQL 并查询")
            self.question_entry.configure(highlightcolor="#4F46E5")

    def _do_query(self):
        question = self.question_var.get().strip()
        if not question:
            self._set_status("请输入问题")
            return

        # 判断是否是追问
        is_followup = (
            self.history.last_turn is not None
            and getattr(self.history.last_turn, "is_narrowable", False)
        )
        status_msg = "缩小范围中 ..." if is_followup else "查询中 ..."

        self._set_status(status_msg)
        self.query_btn.configure(text=status_msg, state="disabled")
        self.root.update_idletasks()

        try:
            result = self.engine.ask_with_context(question, self.history)
            self._render_result(result)
            # ── 存储本轮结果 + 条件栈, 用于后续追问 ──
            if result.parsed.query_type in ("multi_filter", "filter", "follow_up", "brand_search"):
                if result.rows:
                    turn = self.history.last_turn
                    if turn:
                        turn.result_models = [r["model_name"] for r in result.rows]
                        # 构建条件栈 (统一为 list[dict] 格式)
                        if result.parsed.query_type == "follow_up":
                            turn.active_conditions = result.parsed.value
                        elif result.parsed.query_type == "multi_filter":
                            turn.active_conditions = result.parsed.value if isinstance(result.parsed.value, list) else None
                        elif result.parsed.query_type == "filter" and result.parsed.field and result.parsed.field != "multi":
                            turn.active_conditions = [{
                                "field": result.parsed.field,
                                "operator": result.parsed.operator or "=",
                                "value": result.parsed.value,
                            }]
                        elif result.parsed.query_type == "brand_search" and result.parsed.value:
                            turn.active_conditions = [{
                                "field": "brand", "operator": "=", "value": result.parsed.value,
                            }]
        except Exception as e:
            self._render_error(str(e))
        finally:
            self._update_narrow_indicator()
            self.query_btn.configure(state="normal")

    def _render_result(self, result):
        # 问题分类显示
        type_display = result.parsed.query_type
        if type_display == "multi_filter":
            type_display = "多条件筛选"
        elif type_display == "follow_up":
            type_display = "追问缩窄"
        elif type_display == "filter":
            type_display = "条件过滤"
        self.parse_labels["问题分类"].configure(text=type_display)
        self.parse_labels["匹配表"].configure(text=result.parsed.table)

        # 匹配字段: 多条件时展示条件摘要
        if result.parsed.query_type in ("multi_filter", "follow_up"):
            conds = result.parsed.value if isinstance(result.parsed.value, list) else []
            cond_str = " | ".join(
                f"{c['field']}{c['operator']}{c['value']}" for c in conds
            ) if conds else "-"
            self.parse_labels["匹配字段"].configure(text=cond_str[:60])
        else:
            self.parse_labels["匹配字段"].configure(text=result.parsed.field or "-")

        self.parse_labels["缓存命中"].configure(text="是" if result.from_cache else "否")

        self.sql_text.configure(state="normal")
        self.sql_text.delete("1.0", "end")
        self.sql_text.insert("1.0", result.sql)
        self.sql_text.configure(state="disabled")

        for col in self.result_tree["columns"]:
            self.result_tree.heading(col, text="")
        self.result_tree["columns"] = []
        for item in self.result_tree.get_children():
            self.result_tree.delete(item)

        if result.error:
            self.answer_var.set(f"X  {result.error}")
            self.answer_label.configure(fg=C_ERROR, bg=C_ERROR_BG)
            self._set_status("查询出错")
            return

        if result.rows:
            columns = list(result.rows[0].keys())
            self.result_tree["columns"] = columns
            for col in columns:
                self.result_tree.heading(col, text=col)
                self.result_tree.column(col, width=max(80, 520 // len(columns)), minwidth=60)
            for row in result.rows:
                self.result_tree.insert("", "end", values=[str(row.get(col, "")) for col in columns])

            self.answer_var.set(f">>  {result.answer}")
            self.answer_label.configure(fg=C_SUCCESS, bg=C_SUCCESS_BG)
            self._set_status(f"查询完成  ·  返回 {len(result.rows)} 条结果")
        else:
            self.answer_var.set(f"i  {result.answer}")
            self.answer_label.configure(fg=C_WARNING, bg=C_WARNING_BG)
            self._set_status("查询完成  ·  无结果")

    def _render_error(self, msg):
        self.answer_var.set(f"X  系统错误: {msg}")
        self.answer_label.configure(fg=C_ERROR, bg=C_ERROR_BG)
        self._set_status("查询异常")

    @staticmethod
    def _bind_hover(widget, normal, hover):
        widget.bind("<Enter>", lambda e: widget.configure(bg=hover))
        widget.bind("<Leave>", lambda e: widget.configure(bg=normal))

    def run(self):
        self.root.mainloop()


def ensure_database() -> Path:
    if not DEFAULT_DB_PATH.exists():
        initialize_database(DEFAULT_DB_PATH)
    return DEFAULT_DB_PATH


if __name__ == "__main__":
    ProductQAApp().run()
