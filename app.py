import base64
import json
import os
from html import escape
from pathlib import Path
from time import perf_counter

import streamlit as st

from nl2sql.database import (
    DEFAULT_DATA_PATH,
    DEFAULT_DB_PATH,
    DEFAULT_INVENTORY_PATH,
    DEFAULT_PROMOTIONS_PATH,
    DEFAULT_REVIEWS_PATH,
    DEFAULT_SALES_PATH,
    DEFAULT_SCHEMA_PATH,
    DEFAULT_SPECS_PATH,
    DEFAULT_SOURCES_PATH,
    DEFAULT_TAGS_PATH,
    initialize_database,
    query_database,
)
from nl2sql.config import deepseek_api_key, deepseek_model
from nl2sql.conversation import ConversationHistory
from nl2sql.engine import ProductQAEngine
from nl2sql.evaluator import DEFAULT_EVAL_CASES, evaluate_cases
from nl2sql.explainer import explain_sql
from nl2sql.llm import DeepSeekClient
from nl2sql.dynamic_schema import SchemaCatalog
from nl2sql.official_data import (
    DEFAULT_OFFICIAL_DB_PATH,
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_TEST_PATH,
    DEFAULT_OFFICIAL_VALIDATION_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    initialize_official_sample_database,
    load_jsonl,
)
from nl2sql.official_engine import OfficialQAEngine
from nl2sql.latency import load_official_metrics
from nl2sql.official_nl2sql import OfficialDeepSeekGenerator
from nl2sql.official_router import (
    HybridOfficialSQLPlanner,
    OfficialPredictionCache,
    UnavailableOfficialModelGenerator,
)
from nl2sql.recommend import (
    SCENE_DESC, SCENE_EMOJI, SCENE_LABELS, SCENE_PROFILES, WEIGHT_LABELS,
    explain_recommendation,
)
from nl2sql.schema import ATTRIBUTE_INDEX, FIELD_ALIASES, SCHEMA_MAP, TABLE_KEYWORDS
from nl2sql.validator import is_safe_select
from nl2sql.ui_state import (
    apply_source_selection,
    fill_query_draft,
    initialize_ui_state,
    mode_key,
    persist_query_draft,
    prepare_query_draft,
    current_query_widget_key,
    query_widget_key,
    select_example_question,
)


INTERACTIVE_DEEPSEEK_MODEL = "deepseek-v4-flash"
INTERACTIVE_DEEPSEEK_TIMEOUT = 15

STREAMING_STEPS = [
    "正在识别问题意图",
    "正在匹配表结构和字段",
    "正在生成 SQL",
    "正在执行数据库查询",
    "正在组织自然语言回答",
]


SAMPLE_QUESTIONS = [
    "联想 ThinkBook 14+ 的价格是多少？",
    "AirPods Pro 2 还有库存吗？",
    "哪些手机电池容量大于 5000mAh？",
    "价格低于 3000 元的手机有哪些？",
    "一共有多少款手机？",
    "最贵的笔记本电脑价格是多少？",
    "销量最高的手机有哪些？",
    "有哪些支持降噪的耳机？",
    "库存低于 10 的耳机有哪些？",
    "续航大于 7 小时的耳机有哪些？",
]

SIDEBAR_QUESTION_GROUPS = {
    "价格查询": [
        "联想 ThinkBook 14+ 的价格是多少？",
        "价格低于 3000 元的手机有哪些？",
        "最贵的笔记本电脑价格是多少？",
    ],
    "库存查询": [
        "AirPods Pro 2 还有库存吗？",
        "库存低于 10 的耳机有哪些？",
        "哪些商品需要补货？",
    ],
    "推荐查询": [
        "销量最高的手机有哪些？",
        "学生党预算有限推荐手机",
        "最近新增的商品有哪些？",
    ],
}

OFFICIAL_QUESTION_GROUPS = {
    "空调查询": [
        "有哪些支持WiFi控制和语音控制的一级能效壁挂式空调？",
        "哪些空调能在零下15度制热，而且年耗电量不超过250度？",
    ],
    "电脑多表": [
        "想买还在售的LG笔记本，屏幕刷新率至少240Hz且亮度不低于400nit，按官方指导价升序排列。",
        "按品牌统计笔记本型号数量和平均官方指导价。",
    ],
    "数码与耳机": [
        "查询支持主动降噪且续航时间较长的耳机。",
        "哪些数码相机支持WiFi、蓝牙和4K视频？",
    ],
    "电动车": [
        "查询车架材质是铝合金、续航里程大于80公里的电动车。",
        "想买后轮驱动、充电不超过6小时且有TFT仪表盘的电动车。",
    ],
}

MULTITABLE_QUESTIONS = [
    "最近一个月销量最高的手机是哪款？",
    "哪些耳机库存低于 10 件？",
    "哪些商品需要补货？",
    "华为商品总销量是多少？",
    "哪些手机销量高但库存不足？",
]

SCORED_RECOMMEND_QUESTIONS = [
    "学生党预算有限推荐手机",
    "经常出差轻薄笔记本推荐",
    "通勤用的耳机有什么推荐",
    "打游戏高性价比手机推荐",
    "拍照好的手机推荐",
]


EXPECTED_DATA_COUNTS = {
    "phone_info": 30,
    "laptop_info": 20,
    "earphone_info": 20,
}


PIPELINE_STEPS = [
    {"title": "问题分类", "desc": "识别价格、库存、筛选、统计、排序等意图"},
    {"title": "表结构匹配", "desc": "用商品类型词典匹配 phone、laptop、earphone 表"},
    {"title": "字段匹配", "desc": "把价格、库存、电池、续航、销量等词映射到字段"},
    {"title": "SQL 生成", "desc": "根据模板生成可解释、可执行的 SELECT 查询"},
    {"title": "SQL 安全校验", "desc": "只允许 SELECT，拦截 DROP、DELETE、UPDATE 等危险语句"},
    {"title": "结果回复", "desc": "执行 SQLite 查询，并转成自然语言回答"},
]

TECH_TIMELINE_STEPS = [
    {"title": "问题分类", "desc": "识别用户是查价格、库存、筛选、统计还是推荐"},
    {"title": "表结构匹配", "desc": "定位 phone_info、laptop_info、earphone_info 或业务表"},
    {"title": "字段匹配", "desc": "把价格、库存、续航、评分等口语词映射到字段"},
    {"title": "SQL 生成", "desc": "生成安全可执行的 SELECT 查询语句"},
    {"title": "结果解释", "desc": "执行查询并组织自然语言客服回复"},
]


COMPLEXITY_ROWS = [
    ("问题标准化", "O(k)", "k 为用户问题长度"),
    ("表匹配", "O(t)", "t 为商品表数量"),
    ("字段匹配", "O(m)", "m 为字段数量"),
    ("无索引查询", "O(n)", "n 为商品记录数"),
    ("有索引查询", "约 O(log n)", "价格、销量等字段建有索引"),
    ("缓存命中", "O(1)", "标准化问题作为字典 key"),
]


def ensure_database() -> Path:
    needs_rebuild = not DEFAULT_DB_PATH.exists()
    if DEFAULT_DB_PATH.exists():
        db_mtime = DEFAULT_DB_PATH.stat().st_mtime
        source_paths = (
            DEFAULT_DATA_PATH,
            DEFAULT_SALES_PATH,
            DEFAULT_INVENTORY_PATH,
            DEFAULT_REVIEWS_PATH,
            DEFAULT_PROMOTIONS_PATH,
            DEFAULT_TAGS_PATH,
            DEFAULT_SOURCES_PATH,
            DEFAULT_SPECS_PATH,
            DEFAULT_SCHEMA_PATH,
        )
        needs_rebuild = any(path.exists() and path.stat().st_mtime > db_mtime for path in source_paths)
    if needs_rebuild:
        initialize_database(DEFAULT_DB_PATH)
    return DEFAULT_DB_PATH


def ensure_official_database() -> Path:
    source_paths = [DEFAULT_OFFICIAL_DDL_PATH, *DEFAULT_OFFICIAL_XLSX_DIR.glob("*.xlsx")]
    needs_rebuild = not DEFAULT_OFFICIAL_DB_PATH.exists()
    if DEFAULT_OFFICIAL_DB_PATH.exists():
        db_mtime = DEFAULT_OFFICIAL_DB_PATH.stat().st_mtime
        needs_rebuild = any(path.stat().st_mtime > db_mtime for path in source_paths if path.exists())
    if needs_rebuild:
        initialize_official_sample_database()
    return DEFAULT_OFFICIAL_DB_PATH


@st.cache_resource(show_spinner=False)
def _cached_official_catalog() -> SchemaCatalog:
    """Cache the SchemaCatalog (DDL parsing + XLSX entity index) across reruns."""
    return SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH).with_xlsx_values(
        DEFAULT_OFFICIAL_XLSX_DIR
    )


@st.cache_resource(show_spinner=False)
def _cached_official_generator() -> OfficialDeepSeekGenerator | UnavailableOfficialModelGenerator:
    """Cache the OfficialDeepSeekGenerator (client + examples) across reruns."""
    api_key = deepseek_api_key()
    catalog = _cached_official_catalog()
    if not api_key:
        return UnavailableOfficialModelGenerator(catalog)
    primary_model = deepseek_model()
    # Flash primary, Pro repair — unless user explicitly chose Pro as primary
    repair_model = "deepseek-v4-pro" if "flash" in primary_model else primary_model
    return OfficialDeepSeekGenerator(
        api_key=api_key,
        catalog=catalog,
        model=primary_model,
        timeout=INTERACTIVE_DEEPSEEK_TIMEOUT,
        max_repair_attempts=1,
        repair_model=repair_model,
    )


def _model_tag() -> str:
    primary = deepseek_model()
    repair = "deepseek-v4-pro" if "flash" in primary else primary
    return f"{primary}" + (f" (修复: {repair})" if repair != primary else "")


def build_official_engine(answer_mode: str = "fast") -> OfficialQAEngine | None:
    generator = _cached_official_generator()
    db_path = ensure_official_database()
    output_dir = Path(__file__).resolve().parent / "output"
    prediction_cache = OfficialPredictionCache.from_files(
        generator.catalog,
        (
            output_dir / "prediction_val_flash_200.json",
            output_dir / "prediction_test_613.json",
        ),
    )
    planner = HybridOfficialSQLPlanner(generator, prediction_cache=prediction_cache)
    engine = OfficialQAEngine(
        generator=planner,
        db_path=db_path,
        polish_answer=answer_mode == "polished",
    )
    engine._model_tag = (
        "本地/缓存模式" if generator.client.model == "offline" else _model_tag()
    )
    return engine


def build_llm_client():
    api_key = deepseek_api_key()
    if not api_key:
        return None
    return DeepSeekClient(
        api_key=api_key,
        model=INTERACTIVE_DEEPSEEK_MODEL,
        timeout=INTERACTIVE_DEEPSEEK_TIMEOUT,
    )


def run_query(
    question: str,
    enable_llm: bool = False,
    llm_strategy: str = "fallback",
    answer_mode: str = "fast",
) -> tuple[ProductQAEngine, object]:
    import streamlit as st

    db_path = ensure_database()
    llm_client = build_llm_client() if enable_llm else None
    engine = ProductQAEngine(
        db_path,
        llm_client=llm_client,
        enable_llm=bool(llm_client and enable_llm),
        llm_polish=bool(llm_client and enable_llm and answer_mode == "polished"),
        llm_strategy=llm_strategy,
    )
    cache_key = (question.strip(), bool(enable_llm), llm_strategy, answer_mode)
    query_cache = st.session_state.setdefault("query_cache", {})
    if cache_key in query_cache:
        cached = query_cache[cache_key]
        cached.from_cache = True
        cached.elapsed_ms = 1
        return engine, cached
    start = perf_counter()
    result = engine.ask(question)
    result.elapsed_ms = max(1, int((perf_counter() - start) * 1000))
    query_cache[cache_key] = result
    return engine, result


def database_overview(db_path: Path) -> list[dict]:
    rows = []
    for table_name, info in SCHEMA_MAP.items():
        count = query_database(db_path, f"SELECT COUNT(*) AS total_count FROM {table_name}")[0]["total_count"]
        rows.append(
            {
                "数据表": table_name,
                "业务含义": info.display_name,
                "记录数": count,
                "字段数": len(info.fields),
                "状态": "已扩充" if count >= EXPECTED_DATA_COUNTS[table_name] else "偏少",
            }
        )
    return rows


def business_table_overview(db_path: Path) -> list[dict]:
    sales_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM sales_report")[0]["total_count"]
    inventory_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM inventory")[0]["total_count"]
    review_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM reviews")[0]["total_count"]
    promotion_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM promotions")[0]["total_count"]
    tag_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM product_tags")[0]["total_count"]
    source_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM product_sources")[0]["total_count"]
    spec_count = query_database(db_path, "SELECT COUNT(*) AS total_count FROM product_specs")[0]["total_count"]
    return [
        {"数据表": "sales_report", "业务含义": "历史销售报表", "记录数": sales_count, "用途": "销量排名、品牌总销量、销售额统计"},
        {"数据表": "inventory", "业务含义": "库存状态表", "记录数": inventory_count, "用途": "低库存筛选、补货建议、库存状态查询"},
        {"数据表": "reviews", "业务含义": "评价摘要", "记录数": review_count, "用途": "评分、口碑、评论数推荐"},
        {"数据表": "promotions", "业务含义": "促销活动", "记录数": promotion_count, "用途": "优惠、促销价筛选"},
        {"数据表": "product_tags", "业务含义": "用途标签", "记录数": tag_count, "用途": "学生党、通勤、办公、性价比推荐"},
        {"数据表": "product_sources", "业务含义": "真实数据来源", "记录数": source_count, "用途": "公开来源追溯"},
        {"数据表": "product_specs", "业务含义": "扩展规格", "记录数": spec_count, "用途": "重量、颜色、屏幕、保修、连接方式查询"},
    ]


def table_summary() -> list[dict]:
    return [
        {
            "数据表": table_name,
            "业务含义": info.display_name,
            "字段数量": len(info.fields),
            "主要字段": "、".join(info.fields),
        }
        for table_name, info in SCHEMA_MAP.items()
    ]


def answer_card_html(answer: str, row_count: int, from_cache: bool, sql_safe: bool, elapsed_ms: int | None = None) -> str:
    safe_text = escape(answer)
    sql_status = "SQL 校验通过" if sql_safe else "SQL 校验未通过"
    cache_status = "缓存命中" if from_cache else "缓存未命中"
    latency_status = f"耗时 {elapsed_ms} ms" if elapsed_ms is not None else "耗时待统计"
    return f"""
    <div class="featured-answer">
      <div class="answer-kicker">智能客服回复</div>
      <div class="answer-body">{safe_text}</div>
      <div class="answer-meta">{sql_status} · 返回 {row_count} 条 · {cache_status} · {latency_status}</div>
    </div>
    """


def timing_rows(result) -> list[dict]:
    timings = getattr(result, "timings", {}) or {}
    labels = {
        "parse_and_sql": "问题解析与SQL生成",
        "llm_sql": "DeepSeek SQL生成",
        "sql_generation": "官方Schema SQL生成",
        "database": "数据库查询",
        "answer": "答案生成",
        "cache": "缓存读取",
        "total": "总耗时",
    }
    return [
        {"阶段耗时": labels.get(key, key), "耗时ms": value}
        for key, value in timings.items()
    ]


def load_css(st):
    st.markdown(
        """
        <style>
        :root {
            --accent: #2563eb;
            --accent-strong: #172554;
            --accent-soft: #dbeafe;
            --accent-cyan: #0e7490;
            --ink-strong: #0f172a;
            --ink: #172033;
            --muted: #667085;
            --line: rgba(148, 163, 184, .24);
            --surface: #ffffff;
            --surface-soft: #f8fafc;
            --warning: #b45309;
            --info: #2563eb;
            --glass: rgba(255, 255, 255, .76);
            --shadow-sm: 0 10px 26px rgba(15, 23, 42, .06);
            --shadow-md: 0 18px 46px rgba(15, 23, 42, .09);
        }

        .stApp {
            background:
                linear-gradient(135deg, rgba(59, 130, 246, .10) 0%, transparent 26%),
                linear-gradient(180deg, #f6f9fd 0%, #eaf1f8 100%);
            color: var(--ink);
        }

        [data-testid="stHeader"] {
            display: none;
        }

        .block-container {
            padding-top: .85rem;
            padding-bottom: 2.6rem;
            max-width: 1480px;
        }

        [data-testid="stSidebar"] {
            background: rgba(248, 250, 252, .88);
            border-right: 1px solid rgba(148, 163, 184, .22);
            box-shadow: 8px 0 26px rgba(15, 23, 42, .04);
        }

        [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding-top: 1.1rem;
        }

        [data-testid="stSidebar"] h1 {
            font-size: 1.25rem;
            color: var(--ink-strong);
            margin-bottom: .2rem;
        }

        .sidebar-group-title {
            margin: 1rem 0 .45rem;
            padding: .22rem .55rem;
            border-radius: 999px;
            background: rgba(37, 99, 235, .09);
            color: #1d4ed8;
            font-size: .78rem;
            font-weight: 800;
            display: inline-flex;
        }

        [data-testid="stSidebar"] .stButton > button {
            min-height: 42px;
            justify-content: flex-start;
            text-align: left;
            border-radius: 12px;
            border: 1px solid rgba(148, 163, 184, .18);
            background: rgba(255, 255, 255, .78);
            color: #243047;
            font-size: .9rem;
            line-height: 1.35;
            box-shadow: 0 8px 20px rgba(15, 23, 42, .035);
            white-space: normal;
        }

        [data-testid="stSidebar"] .stButton > button:hover {
            background: #ffffff;
            border-color: rgba(37, 99, 235, .35);
            color: #1d4ed8;
            transform: translateY(-1px);
        }

        .hero {
            padding: .35rem 0 .7rem 0;
            margin-bottom: .15rem;
        }

        .hero h1 {
            margin: 0 0 .25rem 0;
            font-size: 2.05rem;
            letter-spacing: 0;
            color: var(--ink-strong);
        }

        .hero p {
            margin: 0;
            color: var(--muted);
            font-size: 1rem;
        }

        .version-pill {
            display: inline-flex;
            align-items: center;
            gap: .35rem;
            padding: .28rem .62rem;
            border-radius: 999px;
            background: rgba(37, 99, 235, .10);
            color: #1d4ed8;
            font-size: .82rem;
            font-weight: 750;
            margin-bottom: .45rem;
        }

        .badge-row {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            gap: .7rem;
            margin: .15rem 0 1.05rem 0;
        }

        .status-badge {
            min-height: 92px;
            padding: .82rem .92rem;
            border-radius: 16px;
            background: var(--glass);
            border: 1px solid rgba(255, 255, 255, .82);
            box-shadow: var(--shadow-sm);
            backdrop-filter: blur(12px);
        }

        .status-badge span {
            display: block;
            color: var(--muted);
            font-size: .78rem;
            margin-bottom: .18rem;
        }

        .status-badge strong {
            display: block;
            color: var(--ink-strong);
            font-size: 1.45rem;
            line-height: 1.15;
            font-weight: 850;
        }

        .workspace-title {
            margin: .15rem 0 .75rem 0;
            padding: 1.05rem 1.15rem;
            border: 1px solid rgba(255, 255, 255, .82);
            border-radius: 18px;
            background: var(--glass);
            box-shadow: var(--shadow-md);
            backdrop-filter: blur(12px);
        }

        .workspace-title strong {
            display: block;
            margin-bottom: .25rem;
            color: var(--ink-strong);
            font-size: 1.05rem;
        }

        .section-label {
            margin: .2rem 0 .5rem 0;
            color: var(--ink-strong);
            font-size: 1.04rem;
            font-weight: 750;
        }

        .mini-panel {
            padding: .85rem .95rem;
            border: 1px solid var(--line);
            border-radius: 14px;
            background: var(--surface);
            box-shadow: 0 8px 18px rgba(15, 23, 42, .045);
            min-height: 92px;
        }

        .mini-panel strong {
            display: block;
            color: var(--ink-strong);
            margin-bottom: .35rem;
        }

        .analysis-grid {
            display: grid;
            grid-template-columns: repeat(2, minmax(0, 1fr));
            gap: .55rem;
        }

        .analysis-item {
            padding: .72rem .78rem;
            border: 1px solid var(--line);
            border-radius: 12px;
            background: #ffffff;
            min-height: 76px;
        }

        .analysis-label {
            color: var(--muted);
            font-size: .78rem;
            margin-bottom: .28rem;
            white-space: nowrap;
        }

        .analysis-value {
            color: var(--ink-strong);
            font-size: .92rem;
            font-weight: 750;
            line-height: 1.35;
            overflow-wrap: anywhere;
        }

        .card {
            padding: 1rem;
            border: 1px solid var(--line);
            border-radius: 16px;
            background: var(--glass);
            box-shadow: var(--shadow-sm);
            backdrop-filter: blur(10px);
            margin-bottom: .85rem;
        }

        .muted {
            color: var(--muted);
            font-size: .9rem;
        }

        .pipeline-card {
            min-height: 104px;
            padding: .85rem .92rem;
            border: 1px solid rgba(37, 99, 235, .12);
            border-radius: 14px;
            background: rgba(255, 255, 255, .92);
            box-shadow: 0 12px 26px rgba(15, 23, 42, .055);
        }

        .pipeline-card strong {
            display: block;
            margin-bottom: .35rem;
            color: var(--ink);
        }

        .pipeline-card span {
            color: var(--muted);
            font-size: .86rem;
        }

        .featured-answer {
            position: relative;
            margin: 0 0 .8rem 0;
            padding: 1.05rem 1.15rem;
            border: 1px solid rgba(37, 99, 235, .24);
            border-left: 6px solid #2563eb;
            border-radius: 18px;
            background: rgba(239, 246, 255, .92);
            box-shadow: 0 18px 40px rgba(37, 99, 235, .13);
        }

        .answer-kicker {
            display: inline-block;
            padding: .2rem .5rem;
            border-radius: 999px;
            background: #1d4ed8;
            color: #ffffff;
            font-size: .78rem;
            font-weight: 700;
            margin-bottom: .7rem;
        }

        .answer-body {
            color: #0f172a;
            font-size: 1.24rem;
            line-height: 1.65;
            font-weight: 650;
        }

        .answer-meta {
            margin-top: .85rem;
            color: #1d4ed8;
            font-size: .9rem;
            font-weight: 600;
        }

        .empty-answer {
            padding: 1rem 1.1rem;
            border: 1px solid #fde68a;
            border-radius: 14px;
            background: #fffbeb;
            color: #92400e;
            line-height: 1.65;
        }

        .chat-empty-state {
            min-height: 300px;
            margin-top: .9rem;
            padding: 2.2rem 1.8rem;
            border-radius: 22px;
            border: 1px dashed rgba(37, 99, 235, .25);
            background:
                linear-gradient(135deg, rgba(37, 99, 235, .08), rgba(14, 116, 144, .05)),
                rgba(255, 255, 255, .64);
            box-shadow: inset 0 0 0 1px rgba(255, 255, 255, .62);
            color: #475569;
            display: flex;
            flex-direction: column;
            justify-content: center;
            gap: .5rem;
        }

        .chat-empty-state strong {
            color: var(--ink-strong);
            font-size: 1.35rem;
        }

        .chat-empty-state span {
            line-height: 1.7;
        }

        .waiting-answer {
            padding: 1.05rem 1.15rem;
            border: 1px dashed #94a3b8;
            border-left: 6px solid #2563eb;
            border-radius: 16px;
            background: #f8fafc;
            color: #475569;
            line-height: 1.7;
            min-height: 142px;
        }

        .query-result-title {
            margin: .8rem 0 .45rem 0;
            color: var(--ink-strong);
            font-size: 1.05rem;
            font-weight: 750;
        }

        div[data-testid="stMetric"] {
            padding: .75rem .8rem;
            border: 1px solid var(--line);
            border-radius: 14px;
            background: #ffffff;
        }

        div[data-testid="stForm"] {
            border: 1px solid rgba(255, 255, 255, .82);
            border-radius: 18px;
            padding: .7rem .8rem .25rem;
            background: rgba(255, 255, 255, .76);
            box-shadow: var(--shadow-sm);
            backdrop-filter: blur(12px);
            margin-bottom: .8rem;
        }

        div[data-testid="stTextInput"] input {
            min-height: 46px;
            border-radius: 14px;
            border: 1px solid rgba(148, 163, 184, .24);
            background: #ffffff;
            color: var(--ink-strong);
            font-size: .98rem;
        }

        .stButton > button {
            border-radius: 13px;
            border: 1px solid rgba(37, 99, 235, .16);
            background: #ffffff;
            color: #1e3a8a;
            font-weight: 700;
            padding: .65rem 1rem;
            box-shadow: 0 8px 18px rgba(15, 23, 42, .05);
        }

        .stButton > button:hover {
            background: #eff6ff;
            color: #1d4ed8;
        }

        .stButton > button:focus,
        .stButton > button:active {
            background: #1d4ed8 !important;
            color: #ffffff !important;
            border-color: #1d4ed8 !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, .18) !important;
        }

        .technical-panel {
            position: sticky;
            top: 1rem;
            padding: 1.05rem;
            border-radius: 20px;
            background: var(--glass);
            box-shadow: var(--shadow-md);
            border: 1px solid rgba(255, 255, 255, .82);
            backdrop-filter: blur(12px);
        }

        .tech-title {
            font-size: 1.05rem;
            font-weight: 800;
            color: var(--ink-strong);
            margin-bottom: .25rem;
        }

        .tech-subtitle {
            color: var(--muted);
            font-size: .86rem;
            margin-bottom: .8rem;
        }

        .tech-node {
            position: relative;
            display: grid;
            grid-template-columns: 28px 1fr;
            gap: .55rem;
            padding: .72rem .2rem .72rem .05rem;
            border-bottom: 0;
        }

        .tech-node::before {
            content: "";
            position: absolute;
            left: 12px;
            top: 36px;
            bottom: -12px;
            width: 2px;
            background: rgba(37, 99, 235, .15);
        }

        .tech-node:last-child::before {
            display: none;
        }

        .tech-dot {
            width: 24px;
            height: 24px;
            border-radius: 999px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            background: #dbeafe;
            color: #1d4ed8;
            font-size: .78rem;
            font-weight: 800;
        }

        .tech-node.active .tech-dot {
            background: #2563eb;
            color: #ffffff;
            box-shadow: 0 0 0 4px rgba(37, 99, 235, .12);
        }

        .tech-node strong {
            display: block;
            color: var(--ink-strong);
            font-size: .92rem;
            margin-bottom: .15rem;
        }

        .tech-node span {
            color: var(--muted);
            font-size: .78rem;
            line-height: 1.4;
        }

        .top-mode-panel {
            padding: .78rem .9rem;
            border-radius: 18px;
            background: var(--glass);
            border: 1px solid rgba(255, 255, 255, .82);
            box-shadow: var(--shadow-sm);
            margin-top: .1rem;
            overflow: hidden;
            backdrop-filter: blur(12px);
        }

        .top-mode-title {
            color: var(--ink-strong);
            font-size: .98rem;
            font-weight: 800;
            margin-bottom: .2rem;
        }

        .top-mode-caption {
            color: var(--muted);
            font-size: .78rem;
            line-height: 1.45;
            margin-bottom: .45rem;
        }

        .mode-tags {
            display: flex;
            gap: .38rem;
            flex-wrap: wrap;
            margin-top: .45rem;
        }

        .mode-tag {
            display: inline-flex;
            align-items: center;
            border-radius: 999px;
            padding: .18rem .55rem;
            font-size: .76rem;
            font-weight: 800;
            background: rgba(37, 99, 235, .09);
            color: #1d4ed8;
            border: 1px solid rgba(37, 99, 235, .14);
        }

        .mode-tag.muted-tag {
            color: #475569;
            background: rgba(100, 116, 139, .10);
            border-color: rgba(100, 116, 139, .16);
        }

        .product-detail-card {
            display: flex;
            gap: 1.25rem;
            margin: 0 0 .8rem 0;
            padding: 1.15rem 1.25rem;
            border: 1px solid rgba(37, 99, 235, .20);
            border-left: 6px solid #2563eb;
            border-radius: 16px;
            background: #ffffff;
            box-shadow: 0 16px 34px rgba(37, 99, 235, .10);
        }

        .product-card-image-col {
            flex: 0 0 180px;
            display: flex;
            flex-direction: column;
            align-items: center;
        }

        .product-card-image-wrapper {
            position: relative;
            width: 160px;
            height: 160px;
            border-radius: 12px;
            background: #f1f5f9;
            display: flex;
            align-items: center;
            justify-content: center;
            border: 1px solid #e2e8f0;
        }

        .product-card-image-fallback {
            position: absolute;
            font-size: 3rem;
            color: #94a3b8;
            pointer-events: none;
        }

        .product-card-image {
            position: relative;
            z-index: 1;
            width: 100%;
            height: 100%;
            object-fit: contain;
        }

        .product-card-specs-col {
            flex: 1;
            min-width: 0;
        }

        .product-card-header {
            margin-bottom: .65rem;
        }

        .product-card-name {
            margin: 0 0 .15rem 0;
            font-size: 1.35rem;
            font-weight: 800;
            color: #0f172a;
        }

        .product-card-brand {
            display: inline-block;
            padding: .12rem .45rem;
            border-radius: 6px;
            background: #dbeafe;
            color: #1d4ed8;
            font-size: .82rem;
            font-weight: 700;
            margin-right: .45rem;
        }

        .product-card-category {
            display: inline-block;
            padding: .12rem .45rem;
            border-radius: 6px;
            background: #e8eef5;
            color: #475569;
            font-size: .82rem;
            font-weight: 600;
        }

        .product-card-specs {
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: .35rem .6rem;
            margin-bottom: .7rem;
        }

        .spec-item {
            display: flex;
            flex-direction: column;
            gap: .08rem;
            padding: .3rem .45rem;
            border-radius: 8px;
            background: #f8fafc;
        }

        .spec-label {
            font-size: .72rem;
            color: #667085;
            font-weight: 600;
        }

        .spec-value {
            font-size: .92rem;
            color: #0f172a;
            font-weight: 700;
        }

        .product-card-answer {
            padding: .55rem .7rem;
            border-radius: 10px;
            background: #eff6ff;
            color: #1e3a8a;
            font-size: .92rem;
            line-height: 1.5;
            border: 1px solid rgba(37, 99, 235, .12);
        }

        /* --- Floating sidebar expand button --- */
        #sidebar-expand-btn {
          position: fixed;
          top: 8px;
          left: 8px;
          z-index: 99999;
          width: 38px;
          height: 38px;
          border-radius: 8px;
          background: #ffffff;
          border: 1px solid #e2e8f0;
          box-shadow: 0 2px 8px rgba(0,0,0,0.08);
          color: #1e3a8a;
          font-size: 20px;
          cursor: pointer;
          display: flex;
          align-items: center;
          justify-content: center;
          line-height: 1;
          user-select: none;
          font-family: sans-serif;
        }
        #sidebar-expand-btn:hover {
          background: #eff6ff;
        }
        /* Prevent parent containers from clipping the fixed-position button */
        .element-container:has(#sidebar-expand-btn),
        [data-testid="stMarkdownContainer"]:has(#sidebar-expand-btn) {
            overflow: visible !important;
        }

        /* ── V6.3 评分可视化 ──────────────────────────────────── */

        /* Scene badge */
        .scene-badge {
            background: linear-gradient(135deg, #1e3a8a 0%, #3b82f6 100%);
            color: #fff; padding: .6rem 1rem; border-radius: 10px;
            font-size: .95rem; font-weight: 600; margin-bottom: .8rem;
            display: flex; align-items: center; gap: .4rem;
        }
        .scene-badge .scene-emoji { font-size: 1.3rem; }

        /* Scored product card */
        .scored-card {
            display: flex; align-items: flex-start; gap: .8rem;
            padding: .7rem .9rem; margin-bottom: .5rem; border-radius: 10px;
            border: 1px solid #e2e8f0; border-left: 4px solid #3b82f6;
            background: #fff; transition: box-shadow .15s, transform .15s;
        }
        .scored-card:hover {
            box-shadow: 0 4px 16px rgba(0,0,0,.08); transform: translateY(-1px);
        }

        /* Rank badge */
        .scored-card-rank {
            display: inline-flex; align-items: center; justify-content: center;
            min-width: 2rem; height: 2rem; border-radius: 8px;
            font-weight: 800; font-size: .85rem; color: #fff; flex-shrink: 0;
        }
        .scored-card-rank.r1 { background: linear-gradient(135deg, #f59e0b, #d97706); }
        .scored-card-rank.r2 { background: linear-gradient(135deg, #94a3b8, #64748b); }
        .scored-card-rank.r3 { background: linear-gradient(135deg, #d4a574, #b87333); }
        .scored-card-rank.rx { background: #64748b; }

        /* Card body */
        .scored-card-body { flex: 1; min-width: 0; }
        .scored-card-body .card-title {
            font-size: .95rem; font-weight: 700; color: #1e293b;
        }
        .scored-card-body .card-price {
            font-size: .92rem; font-weight: 700; color: #dc2626; margin-left: .4rem;
        }
        .scored-card-body .real-specs {
            font-size: .78rem; color: #64748b; margin: .2rem 0 .35rem; line-height: 1.4;
        }
        .scored-card-body .real-specs span { margin-right: .8rem; }

        /* Score bar */
        .score-bar-wrap {
            display: flex; align-items: center; gap: .5rem; margin: .25rem 0;
        }
        .score-bar-track {
            flex: 1; height: 8px; border-radius: 4px; background: #f1f5f9; overflow: hidden;
        }
        .score-bar-fill { height: 100%; border-radius: 4px; transition: width .3s; }
        .score-bar-fill.high { background: linear-gradient(90deg, #22c55e, #16a34a); }
        .score-bar-fill.mid  { background: linear-gradient(90deg, #eab308, #ca8a04); }
        .score-bar-fill.low  { background: linear-gradient(90deg, #ef4444, #dc2626); }
        .score-bar-label {
            font-size: .78rem; font-weight: 700; color: #334155; white-space: nowrap;
        }

        /* Reason tags */
        .reason-tags { display: flex; gap: .35rem; flex-wrap: wrap; margin-top: .3rem; }
        .reason-tag {
            display: inline-block; padding: .12rem .5rem; border-radius: 20px;
            font-size: .72rem; font-weight: 600; background: #eff6ff; color: #2563eb;
        }

        /* Weight distribution bar (SQL expander) */
        .weight-distro { margin: .5rem 0 .8rem; }
        .weight-distro .wd-title {
            font-size: .85rem; font-weight: 600; margin-bottom: .4rem; color: #334155;
        }
        .weight-row {
            display: flex; align-items: center; gap: .5rem; margin-bottom: .2rem;
            font-size: .78rem;
        }
        .weight-row .wr-label { width: 3rem; text-align: right; color: #64748b; flex-shrink: 0; }
        .weight-row .wr-bar {
            flex: 1; height: 12px; border-radius: 6px; background: #f1f5f9; overflow: hidden;
        }
        .weight-row .wr-fill { height: 100%; border-radius: 6px; }
        .weight-row .wr-pct { width: 2.8rem; font-weight: 600; color: #334155; flex-shrink: 0; }

        /* Dimension score table (SQL expander) */
        .dim-table {
            width: 100%; border-collapse: collapse; font-size: .78rem; margin-top: .5rem;
        }
        .dim-table th, .dim-table td {
            padding: .25rem .4rem; text-align: center; border-bottom: 1px solid #f1f5f9;
        }
        .dim-table th { font-weight: 600; color: #64748b; font-size: .72rem; }
        .dim-table td:first-child { text-align: left; font-weight: 600; color: #1e293b; }
        .dim-table .score-hi {
            background: #dcfce7; color: #166534; border-radius: 3px; padding: .08rem .25rem;
        }
        .dim-table .score-md {
            background: #fef9c3; color: #854d0e; border-radius: 3px; padding: .08rem .25rem;
        }
        .dim-table .score-lo {
            background: #fee2e2; color: #991b1b; border-radius: 3px; padding: .08rem .25rem;
        }

        /* ── V6.3.3 商品详情弹窗（CSS checkbox hack，兼容 Streamlit） ── */

        .scored-modal-chk { display: none; }

        .scored-modal-overlay {
            display: none; position: fixed; inset: 0; z-index: 99999;
            background: rgba(15, 23, 42, .55); align-items: center;
            justify-content: center; backdrop-filter: blur(4px);
        }

        .scored-modal-chk:checked ~ .scored-modal-overlay {
            display: flex;
        }

        .modal-backdrop {
            position: absolute; inset: 0; cursor: default;
        }

        .scored-modal-content {
            position: relative; width: 520px; max-height: 85vh; overflow-y: auto;
            background: #fff; border-radius: 18px; box-shadow: 0 24px 60px rgba(15,23,42,.25);
            padding: 1.6rem 1.8rem; z-index: 1;
            animation: modalIn .2s ease;
        }

        @keyframes modalIn {
            from { opacity: 0; transform: translateY(20px) scale(.96); }
            to   { opacity: 1; transform: translateY(0) scale(1); }
        }

        .scored-modal-close {
            position: absolute; top: .7rem; right: .9rem;
            width: 32px; height: 32px; border-radius: 50%;
            border: none; background: #f1f5f9; color: #64748b;
            font-size: 1.1rem; cursor: pointer; display: flex;
            align-items: center; justify-content: center;
            transition: background .15s, color .15s; text-decoration: none;
        }
        .scored-modal-close:hover { background: #e2e8f0; color: #1e293b; }

        .modal-product-icon {
            font-size: 3rem; text-align: center; margin-bottom: .4rem;
        }
        .modal-product-name {
            font-size: 1.25rem; font-weight: 800; color: #0f172a; text-align: center;
        }
        .modal-product-brand {
            display: inline-block; padding: .1rem .5rem; border-radius: 6px;
            background: #dbeafe; color: #1d4ed8; font-size: .8rem; font-weight: 700;
            margin: .3rem auto; text-align: center;
        }
        .modal-product-price {
            text-align: center; font-size: 1.5rem; font-weight: 800; color: #dc2626;
            margin: .4rem 0 .6rem;
        }

        .modal-specs-grid {
            display: grid; grid-template-columns: 1fr 1fr; gap: .4rem .7rem;
            margin: .6rem 0 .8rem;
        }
        .modal-spec-item {
            display: flex; justify-content: space-between; padding: .35rem .5rem;
            border-radius: 8px; background: #f8fafc; font-size: .85rem;
        }
        .modal-spec-label { color: #64748b; font-weight: 600; }
        .modal-spec-value { color: #0f172a; font-weight: 700; }

        .modal-score-section { margin: .5rem 0 .7rem; }
        .modal-reason-section {
            display: flex; gap: .35rem; flex-wrap: wrap; justify-content: center;
        }

        /* ── V6.7 product-console layout refresh ───────────────────── */

        .stApp {
            background:
                linear-gradient(90deg, rgba(15, 23, 42, .03) 1px, transparent 1px),
                linear-gradient(180deg, #f4f8fc 0%, #e8f0f7 100%);
            background-size: 24px 24px, auto;
        }

        .block-container {
            padding-top: .75rem;
            max-width: 1520px;
        }

        [data-testid="stSidebar"] {
            width: 260px !important;
            min-width: 260px !important;
            background: linear-gradient(180deg, #0f172a 0%, #142033 100%);
            border-right: 1px solid rgba(255, 255, 255, .08);
            box-shadow: 12px 0 30px rgba(15, 23, 42, .18);
        }

        [data-testid="stSidebar"] h1 {
            color: #f8fafc;
            font-size: 1.2rem;
        }

        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] .stMarkdown,
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
            color: #94a3b8;
        }

        .sidebar-group-title {
            color: #93c5fd;
            background: rgba(59, 130, 246, .16);
            border: 1px solid rgba(147, 197, 253, .18);
            padding: .18rem .48rem;
            font-size: .72rem;
            margin: .78rem 0 .32rem;
        }

        [data-testid="stSidebar"] .stButton > button {
            min-height: 34px;
            padding: .42rem .58rem;
            border-radius: 10px;
            background: rgba(255, 255, 255, .06);
            color: #e2e8f0;
            border: 1px solid rgba(255, 255, 255, .08);
            box-shadow: none;
            font-size: .82rem;
        }

        [data-testid="stSidebar"] .stButton > button:hover {
            background: rgba(37, 99, 235, .72);
            border-color: rgba(147, 197, 253, .45);
            color: #ffffff;
            transform: none;
        }

        [data-testid="stSidebar"] code {
            color: #bfdbfe !important;
            background: rgba(15, 23, 42, .55) !important;
            border: 1px solid rgba(255, 255, 255, .08) !important;
        }

        .hero-console {
            min-height: 138px;
            display: flex;
            align-items: flex-end;
            justify-content: space-between;
            gap: 1rem;
            padding: 1.25rem 1.35rem;
            margin: 0 0 .75rem;
            border-radius: 22px;
            background:
                linear-gradient(135deg, rgba(15, 23, 42, .96), rgba(30, 64, 175, .88)),
                #0f172a;
            box-shadow: 0 24px 58px rgba(15, 23, 42, .18);
            border: 1px solid rgba(255, 255, 255, .12);
        }

        .hero-console h1 {
            color: #ffffff;
            font-size: 1.82rem;
        }

        .hero-console p {
            color: #cbd5e1;
            max-width: 760px;
        }

        .hero-console .version-pill {
            color: #bfdbfe;
            background: rgba(147, 197, 253, .14);
            border: 1px solid rgba(147, 197, 253, .20);
        }

        .hero-tags {
            display: flex;
            gap: .45rem;
            flex-wrap: wrap;
            justify-content: flex-end;
        }

        .hero-tags span {
            border-radius: 999px;
            padding: .25rem .64rem;
            color: #dbeafe;
            background: rgba(255, 255, 255, .09);
            border: 1px solid rgba(255, 255, 255, .13);
            font-size: .78rem;
            font-weight: 800;
            white-space: nowrap;
        }

        .status-badge {
            position: relative;
            overflow: hidden;
            background: rgba(255, 255, 255, .86);
            border-radius: 18px;
            min-height: 98px;
        }

        .status-badge::before {
            content: "";
            position: absolute;
            left: 0;
            right: 0;
            top: 0;
            height: 4px;
            background: linear-gradient(90deg, #2563eb, #38bdf8);
        }

        .status-badge b {
            float: right;
            width: 32px;
            height: 32px;
            border-radius: 10px;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            color: #1d4ed8;
            background: #dbeafe;
            font-size: .95rem;
        }

        .workspace-title {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            margin-top: 0;
        }

        .workspace-stats {
            display: flex;
            gap: .45rem;
            flex-wrap: wrap;
            justify-content: flex-end;
        }

        .workspace-stats span {
            border-radius: 999px;
            padding: .22rem .58rem;
            background: #eef5ff;
            color: #1d4ed8;
            font-size: .78rem;
            font-weight: 800;
            white-space: nowrap;
        }

        .query-result-card-title {
            margin: .7rem 0 .45rem;
            padding: .8rem 1rem;
            border-radius: 16px 16px 0 0;
            background: rgba(15, 23, 42, .88);
            color: #f8fafc;
            font-weight: 850;
            box-shadow: 0 14px 32px rgba(15, 23, 42, .10);
        }

        .chat-empty-state {
            margin-top: 0;
            min-height: 260px;
            border-radius: 0 0 18px 18px;
            background:
                linear-gradient(135deg, rgba(37, 99, 235, .08), rgba(14, 116, 144, .04)),
                rgba(255, 255, 255, .78);
        }

        .system-status-card,
        .technical-panel {
            border-radius: 18px;
            background: rgba(255, 255, 255, .88);
            border: 1px solid rgba(255, 255, 255, .86);
            box-shadow: 0 20px 48px rgba(15, 23, 42, .10);
        }

        .system-status-card {
            padding: 1rem 1rem .9rem;
            margin-bottom: .65rem;
        }

        .system-mode-tags {
            margin-top: .72rem;
        }

        .technical-panel {
            margin-top: .65rem;
        }

        .tech-node {
            grid-template-columns: 30px 1fr;
            padding: .84rem .1rem .84rem .05rem;
        }

        .tech-dot {
            width: 26px;
            height: 26px;
            background: #eff6ff;
            border: 1px solid #bfdbfe;
        }

        div[data-testid="stForm"] {
            border-radius: 18px;
            padding: .72rem .85rem .3rem;
            border: 1px solid rgba(37, 99, 235, .12);
        }

        [data-testid="stChatMessage"] {
            background: rgba(255, 255, 255, .78);
            border: 1px solid rgba(148, 163, 184, .20);
            border-radius: 16px;
            padding: .45rem .65rem;
            box-shadow: 0 10px 24px rgba(15, 23, 42, .05);
            margin-bottom: .55rem;
        }

        /* V6.8 information-architecture refresh: real dashboard console */
        .main .block-container {
            padding-top: .55rem;
            padding-left: 1.05rem;
            padding-right: 1.05rem;
            max-width: 1680px;
        }

        [data-testid="column"] {
            min-width: 0;
        }

        .hero-console {
            min-height: 118px;
            align-items: center;
            margin: 0 0 .7rem;
            padding: 1rem 1.15rem;
            border-radius: 18px;
            background:
                radial-gradient(circle at 8% 20%, rgba(96, 165, 250, .36), transparent 32%),
                linear-gradient(135deg, #0f2a55 0%, #174ea6 52%, #0e7490 100%);
            box-shadow: 0 18px 46px rgba(30, 64, 175, .20);
        }

        .hero-console h1 {
            font-size: clamp(1.55rem, 2.1vw, 2.2rem);
            margin-bottom: .28rem;
            letter-spacing: 0;
        }

        .hero-console p {
            margin: 0;
            font-size: .92rem;
            line-height: 1.55;
        }

        .hero-console .version-pill {
            margin-bottom: .45rem;
            width: fit-content;
        }

        .hero-tags {
            max-width: 260px;
        }

        .badge-row {
            gap: .6rem;
            margin: 0 0 .7rem 0;
        }

        .status-badge {
            min-height: 78px;
            padding: .72rem .78rem;
            border-radius: 18px;
            box-shadow: 0 14px 32px rgba(15, 23, 42, .08);
            border: 1px solid rgba(255, 255, 255, .86);
        }

        .status-badge span {
            font-size: .75rem;
            color: #64748b;
            font-weight: 750;
        }

        .status-badge strong {
            display: block;
            margin-top: .14rem;
            color: #0f172a;
            font-size: 1.38rem;
            line-height: 1.05;
        }

        .qa-console-card,
        .result-console-card {
            padding: .95rem;
            border-radius: 18px;
            background: rgba(255, 255, 255, .90);
            border: 1px solid rgba(255, 255, 255, .88);
            box-shadow: 0 18px 48px rgba(15, 23, 42, .10);
            margin-bottom: .85rem;
        }

        .result-console-card {
            padding: 0;
            overflow: hidden;
        }

        .chat-scroll-shell {
            padding: .72rem .85rem .85rem;
        }

        .result-console-card [data-testid="stVerticalBlockBorderWrapper"] {
            border: 1px solid #e6edf7 !important;
            border-radius: 16px !important;
            background: linear-gradient(180deg, #fbfdff, #f8fbff) !important;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, .82) !important;
        }

        .result-console-card [data-testid="stVerticalBlockBorderWrapper"]::-webkit-scrollbar,
        .result-console-card [data-testid="stVerticalBlock"]::-webkit-scrollbar {
            width: 10px;
        }

        .result-console-card [data-testid="stVerticalBlockBorderWrapper"]::-webkit-scrollbar-thumb,
        .result-console-card [data-testid="stVerticalBlock"]::-webkit-scrollbar-thumb {
            background: #cbd5e1;
            border-radius: 999px;
            border: 3px solid #f8fbff;
        }

        .result-console-card [data-testid="stVerticalBlockBorderWrapper"]::-webkit-scrollbar-thumb:hover,
        .result-console-card [data-testid="stVerticalBlock"]::-webkit-scrollbar-thumb:hover {
            background: #94a3b8;
        }

        .workspace-title {
            padding: 0 0 .72rem;
            margin: 0;
            border-bottom: 1px solid rgba(148, 163, 184, .18);
        }

        .workspace-title strong {
            display: block;
            color: #0f172a;
            font-size: 1.02rem;
            margin-bottom: .18rem;
        }

        .workspace-title .muted {
            font-size: .84rem;
            color: #64748b;
        }

        div[data-testid="stForm"] {
            margin-top: .72rem;
            margin-bottom: .7rem;
            padding: .62rem .7rem .2rem;
            border-radius: 16px;
            background: #f8fbff;
            border: 1px solid rgba(148, 163, 184, .20);
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, .80);
        }

        div[data-testid="stForm"] .stTextInput input {
            min-height: 42px;
            border-radius: 13px;
            background: #ffffff;
        }

        div[data-testid="stForm"] .stButton > button {
            min-height: 42px;
            border-radius: 13px;
            background: linear-gradient(135deg, #2563eb, #0ea5e9);
            border: 0;
            color: #fff;
            font-weight: 850;
            box-shadow: 0 12px 24px rgba(37, 99, 235, .22);
        }

        .query-result-card-title {
            margin: .5rem 0 0;
            padding: .68rem .85rem;
            border-radius: 16px 16px 0 0;
            background: linear-gradient(135deg, #102a56, #174ea6);
            box-shadow: none;
        }

        .chat-empty-state {
            min-height: 186px;
            padding: 1.25rem 1.15rem;
            border-radius: 0 0 18px 18px;
        }

        .chat-empty-state strong {
            font-size: 1.08rem;
        }

        [data-testid="stVerticalBlockBorderWrapper"] {
            border-radius: 0 0 18px 18px;
        }

        .right-status-shell {
            position: sticky;
            top: .8rem;
            padding: .9rem;
            border-radius: 18px;
            background: rgba(255, 255, 255, .76);
            border: 1px solid rgba(255, 255, 255, .88);
            box-shadow: 0 22px 54px rgba(15, 23, 42, .12);
        }

        .system-status-card,
        .technical-panel {
            background: transparent;
            border: 0;
            box-shadow: none;
            border-radius: 0;
        }

        .system-status-card {
            padding: 0 0 .72rem;
            margin: 0 0 .45rem;
            border-bottom: 1px solid rgba(148, 163, 184, .18);
        }

        .system-mode-tags {
            gap: .42rem;
        }

        .mode-tag {
            background: #dbeafe;
            color: #1d4ed8;
            border: 1px solid #bfdbfe;
        }

        .muted-tag {
            background: #f1f5f9;
            color: #334155;
            border-color: #e2e8f0;
        }

        .right-status-shell [data-testid="stExpander"] {
            border: 1px solid rgba(148, 163, 184, .20);
            border-radius: 14px;
            overflow: hidden;
            background: #f8fbff;
            margin-bottom: .7rem;
        }

        .technical-panel {
            margin-top: .2rem;
            padding: 0;
        }

        .tech-title {
            color: #0f172a;
            font-size: .98rem;
            font-weight: 900;
        }

        .tech-subtitle {
            color: #64748b;
            font-size: .78rem;
            line-height: 1.55;
        }

        .tech-node {
            position: relative;
            grid-template-columns: 28px 1fr;
            padding: .62rem 0 .62rem .02rem;
            border-bottom: 1px solid rgba(148, 163, 184, .13);
        }

        .tech-node::before {
            content: "";
            position: absolute;
            left: 13px;
            top: 34px;
            bottom: -9px;
            width: 2px;
            background: #dbeafe;
        }

        .tech-node:last-child::before {
            display: none;
        }

        .tech-dot {
            z-index: 1;
            width: 26px;
            height: 26px;
            color: #1d4ed8;
            background: #dbeafe;
            border: 1px solid #bfdbfe;
            box-shadow: 0 0 0 4px rgba(219, 234, 254, .70);
        }

        .tech-node.active .tech-dot {
            color: #fff;
            background: #2563eb;
            border-color: #2563eb;
        }

        .tech-node strong {
            font-size: .86rem;
        }

        .tech-node span {
            color: #64748b;
            font-size: .76rem;
            line-height: 1.55;
        }

        .auxiliary-panel-stack {
            margin-top: .3rem;
            padding: .85rem;
            border-radius: 18px;
            background: rgba(255, 255, 255, .55);
            border: 1px solid rgba(255, 255, 255, .74);
        }

        /* V6.9 clean course-design dashboard refresh */
        .stApp {
            background: linear-gradient(180deg, #f7f9fd 0%, #eef4fb 100%) !important;
            background-size: auto !important;
        }

        .main .block-container {
            padding-top: .7rem;
            padding-left: 1rem;
            padding-right: 1rem;
            max-width: 1640px;
        }

        [data-testid="stSidebar"] {
            width: 260px !important;
            min-width: 260px !important;
            background: #f9fbff !important;
            border-right: 1px solid #e4ebf5 !important;
            box-shadow: 8px 0 24px rgba(15, 23, 42, .04) !important;
        }

        [data-testid="stSidebar"] [data-testid="stSidebarContent"] {
            padding: 1rem .85rem;
        }

        [data-testid="stSidebar"] h1 {
            color: #102033 !important;
            font-size: 1.08rem !important;
            letter-spacing: 0;
        }

        [data-testid="stSidebar"] p,
        [data-testid="stSidebar"] .stMarkdown,
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
            color: #667085 !important;
        }

        .sidebar-group-title {
            color: #2563eb !important;
            background: #eaf2ff !important;
            border: 0 !important;
            padding: .16rem .48rem !important;
            border-radius: 999px !important;
            font-size: .72rem !important;
            font-weight: 850 !important;
            margin: .82rem 0 .34rem !important;
        }

        [data-testid="stSidebar"] .stButton > button {
            min-height: 32px !important;
            padding: .38rem .58rem !important;
            border-radius: 11px !important;
            background: #ffffff !important;
            color: #243047 !important;
            border: 1px solid #e5ebf3 !important;
            box-shadow: 0 4px 12px rgba(15, 23, 42, .035) !important;
            font-size: .82rem !important;
            line-height: 1.35 !important;
        }

        [data-testid="stSidebar"] .stButton > button:hover {
            background: #eff6ff !important;
            border-color: #bfdbfe !important;
            color: #1d4ed8 !important;
            transform: translateY(-1px);
        }

        [data-testid="stSidebar"] code {
            color: #334155 !important;
            background: #eef4fb !important;
            border: 1px solid #dbe4f0 !important;
        }

        .hero-console {
            min-height: auto !important;
            align-items: center !important;
            margin: 0 0 .65rem !important;
            padding: .95rem 1.05rem !important;
            border-radius: 18px !important;
            background: rgba(255, 255, 255, .94) !important;
            border: 1px solid #e2eaf5 !important;
            box-shadow: 0 10px 26px rgba(15, 23, 42, .055) !important;
        }

        .hero-console h1 {
            color: #102033 !important;
            font-size: clamp(1.35rem, 1.8vw, 1.8rem) !important;
            margin-bottom: .24rem !important;
        }

        .hero-console p {
            color: #5f6f86 !important;
            font-size: .88rem !important;
            line-height: 1.5 !important;
        }

        .hero-console .version-pill {
            color: #2563eb !important;
            background: #eaf2ff !important;
            border: 0 !important;
            margin-bottom: .38rem !important;
        }

        .hero-tags span {
            color: #1d4ed8 !important;
            background: #f0f6ff !important;
            border: 1px solid #dbeafe !important;
            box-shadow: none !important;
        }

        .badge-row {
            gap: .58rem !important;
            margin: 0 0 .68rem 0 !important;
        }

        .status-badge {
            min-height: 72px !important;
            padding: .68rem .76rem !important;
            border-radius: 16px !important;
            background: #ffffff !important;
            border: 1px solid #e5ebf3 !important;
            box-shadow: 0 8px 22px rgba(15, 23, 42, .045) !important;
        }

        .status-badge::before {
            display: none !important;
        }

        .status-badge b {
            background: #eef6ff !important;
            color: #2563eb !important;
            border-radius: 9px !important;
        }

        .status-badge span {
            color: #6b7280 !important;
            font-size: .73rem !important;
        }

        .status-badge strong {
            color: #102033 !important;
            font-size: 1.32rem !important;
            font-weight: 900 !important;
        }

        .qa-console-card,
        .result-console-card {
            border-radius: 18px !important;
            background: #ffffff !important;
            border: 1px solid #e4ebf5 !important;
            box-shadow: 0 10px 28px rgba(15, 23, 42, .055) !important;
            margin-bottom: .72rem !important;
        }

        .qa-console-card {
            padding: .9rem !important;
        }

        .workspace-title {
            border-bottom: 1px solid #edf1f7 !important;
            padding-bottom: .62rem !important;
        }

        .workspace-title strong {
            font-size: 1rem !important;
            color: #102033 !important;
        }

        .workspace-stats span {
            background: #f3f7fc !important;
            color: #41516a !important;
            border: 1px solid #e5ebf3;
        }

        div[data-testid="stForm"] {
            background: #f8fbff !important;
            border: 1px solid #e5ebf3 !important;
            box-shadow: none !important;
            border-radius: 16px !important;
            margin-top: .66rem !important;
        }

        div[data-testid="stForm"] .stTextInput input {
            background: #ffffff !important;
            border: 1px solid #dfe7f1 !important;
            box-shadow: none !important;
        }

        div[data-testid="stForm"] .stButton > button {
            background: #2563eb !important;
            box-shadow: 0 8px 18px rgba(37, 99, 235, .18) !important;
        }

        .query-result-card-title {
            margin: 0 !important;
            padding: .68rem .9rem !important;
            border-radius: 18px 18px 0 0 !important;
            background: #ffffff !important;
            color: #102033 !important;
            border-bottom: 1px solid #edf1f7 !important;
            box-shadow: none !important;
        }

        .result-console-card [data-testid="stDownloadButton"] {
            display: flex;
            justify-content: flex-end;
            padding: .55rem .85rem 0;
        }

        .result-console-card [data-testid="stDownloadButton"] button {
            width: auto !important;
            min-height: 32px;
            border-radius: 999px;
            background: #f8fbff;
            color: #2563eb;
            border: 1px solid #dbe7f6;
            box-shadow: none;
            font-size: .78rem;
            font-weight: 800;
        }

        .chat-empty-state {
            min-height: 168px !important;
            background: linear-gradient(180deg, #fbfdff, #f7faff) !important;
            border: 1px dashed #d6e2f2 !important;
            border-radius: 14px !important;
            margin: .85rem !important;
            color: #667085 !important;
        }

        .chat-empty-state strong {
            color: #102033 !important;
            font-size: 1rem !important;
        }

        .product-detail-card {
            display: block !important;
            margin: .35rem 0 .7rem !important;
            padding: 0 !important;
            border: 1px solid #e4ebf5 !important;
            border-left: 0 !important;
            border-radius: 18px !important;
            background: #ffffff !important;
            box-shadow: 0 10px 28px rgba(15, 23, 42, .06) !important;
            overflow: hidden !important;
        }

        .product-card-answer {
            padding: .82rem 1rem !important;
            border-radius: 0 !important;
            background: linear-gradient(180deg, #f8fbff, #ffffff) !important;
            border-bottom: 1px solid #edf1f7 !important;
            color: #1e3a8a !important;
            font-size: .96rem !important;
            font-weight: 800 !important;
            line-height: 1.65 !important;
        }

        .product-card-main {
            display: flex;
            gap: 1rem;
            padding: 1rem;
        }

        .product-card-image-col {
            flex: 0 0 168px !important;
        }

        .product-card-image-wrapper {
            width: 154px !important;
            height: 154px !important;
            border-radius: 16px !important;
            background: #f7f9fc !important;
            border: 1px solid #e5ebf3 !important;
            box-shadow: inset 0 1px 0 rgba(255, 255, 255, .9);
        }

        .product-card-header {
            display: flex;
            justify-content: space-between;
            gap: .8rem;
            align-items: flex-start;
            margin-bottom: .75rem !important;
        }

        .product-card-name {
            color: #102033 !important;
            font-size: 1.18rem !important;
            font-weight: 900 !important;
        }

        .product-card-brand,
        .product-card-category {
            border-radius: 999px !important;
            padding: .14rem .5rem !important;
            font-size: .75rem !important;
        }

        .stock-pill {
            white-space: nowrap;
            border-radius: 999px;
            padding: .22rem .62rem;
            font-size: .76rem;
            font-weight: 850;
            border: 1px solid #dbe4f0;
            color: #475569;
            background: #f8fafc;
        }

        .stock-pill.in-stock {
            color: #047857;
            background: #ecfdf5;
            border-color: #bbf7d0;
        }

        .stock-pill.out-stock {
            color: #b91c1c;
            background: #fef2f2;
            border-color: #fecaca;
        }

        .product-card-specs {
            grid-template-columns: repeat(3, minmax(0, 1fr)) !important;
            gap: .55rem !important;
            margin-bottom: 0 !important;
        }

        .spec-item {
            padding: .52rem .62rem !important;
            border-radius: 12px !important;
            background: #f8fafc !important;
            border: 1px solid #edf1f7;
        }

        .spec-label {
            color: #7a8799 !important;
            font-size: .7rem !important;
        }

        .spec-value {
            color: #102033 !important;
            font-size: .9rem !important;
        }

        .right-status-shell {
            background: transparent !important;
            border: 0 !important;
            box-shadow: none !important;
            padding: 0 !important;
        }

        .system-status-card,
        .technical-panel {
            background: #ffffff !important;
            border: 1px solid #e4ebf5 !important;
            border-radius: 18px !important;
            box-shadow: 0 10px 26px rgba(15, 23, 42, .05) !important;
            padding: .92rem !important;
            margin-bottom: .72rem !important;
        }

        .system-status-card {
            border-bottom: 1px solid #e4ebf5 !important;
        }

        .system-mode-tags {
            margin-top: .68rem !important;
        }

        .mode-tag {
            background: #eef6ff !important;
            color: #1d4ed8 !important;
            border: 1px solid #dbeafe !important;
            font-size: .74rem !important;
            padding: .2rem .58rem !important;
        }

        .muted-tag {
            background: #f7f9fc !important;
            color: #41516a !important;
            border-color: #e4ebf5 !important;
        }

        .right-status-shell [data-testid="stPopover"] button {
            margin-top: .65rem;
            min-height: 32px;
            border-radius: 999px;
            background: #f8fbff;
            border: 1px solid #dbe7f6;
            color: #2563eb;
            box-shadow: none;
        }

        .right-status-shell [data-testid="stPopover"] {
            display: flex;
            justify-content: flex-end;
        }

        .right-status-shell [data-testid="stPopover"] button {
            width: auto !important;
            padding-left: .72rem !important;
            padding-right: .72rem !important;
            font-size: .78rem !important;
        }

        div[data-testid="stForm"] div[data-testid="column"]:nth-of-type(2) .stButton > button {
            background: #ffffff !important;
            color: #64748b !important;
            border: 1px solid #dfe7f1 !important;
            box-shadow: none !important;
            font-weight: 750 !important;
        }

        div[data-testid="stForm"] div[data-testid="column"]:nth-of-type(2) .stButton > button:hover {
            background: #f8fafc !important;
            color: #334155 !important;
            border-color: #cbd5e1 !important;
        }

        .tech-node {
            padding: .58rem 0 .58rem .02rem !important;
            border-bottom: 1px solid #f0f3f8 !important;
        }

        .tech-node.is-waiting {
            opacity: .48;
            filter: grayscale(.45);
        }

        .tech-node.is-waiting .tech-dot {
            background: #f1f5f9 !important;
            color: #94a3b8 !important;
            border-color: #e2e8f0 !important;
            box-shadow: 0 0 0 3px #f8fafc !important;
        }

        .tech-node.is-waiting strong,
        .tech-node.is-waiting span {
            color: #94a3b8 !important;
        }

        .tech-node.is-waiting::before {
            background: #eef2f7 !important;
        }

        .tech-node::before {
            background: #e5eefb !important;
        }

        .tech-dot {
            background: #eef6ff !important;
            color: #2563eb !important;
            border-color: #dbeafe !important;
            box-shadow: 0 0 0 3px #f5f9ff !important;
        }

        .tech-node.active .tech-dot {
            background: #2563eb !important;
            border-color: #2563eb !important;
            color: #ffffff !important;
        }

        .auxiliary-panel-stack {
            background: #ffffff !important;
            border: 1px solid #e4ebf5 !important;
            box-shadow: 0 8px 22px rgba(15, 23, 42, .04);
        }

        /* V9 unified dual-source dashboard */
        :root {
            --page-bg: #f5f7fb;
            --card-bg: #ffffff;
            --text-primary: #172033;
            --text-secondary: #64748b;
            --text-muted: #94a3b8;
            --border-color: #e5eaf1;
            --border-hover: #cbd5e1;
            --primary: #2f6fed;
            --primary-hover: #1d4ed8;
            --primary-light: #eff6ff;
            --success: #16a34a;
            --success-light: #f0fdf4;
            --warning: #f59e0b;
            --warning-light: #fffbeb;
            --danger: #ef4444;
            --danger-light: #fef2f2;
            --v9-shadow: 0 1px 2px rgba(15, 23, 42, .03), 0 8px 24px rgba(15, 23, 42, .04);
        }

        html, body, .stApp {
            overflow-x: hidden !important;
            font-family: Inter, "PingFang SC", "Microsoft YaHei", Arial, sans-serif !important;
        }

        .stApp {
            background: var(--page-bg) !important;
            color: var(--text-primary) !important;
        }

        .main .block-container {
            width: 100% !important;
            max-width: none !important;
            padding: 10px 16px 32px !important;
        }

        .app-header-copy {
            min-height: 54px;
            display: flex;
            flex-direction: column;
            justify-content: center;
            padding: 4px 0 10px;
        }

        .app-brand {
            color: var(--text-primary);
            font-size: 23px;
            line-height: 1.2;
            font-weight: 700;
            letter-spacing: -.02em;
        }

        .brand-line {
            display: flex;
            align-items: center;
            gap: 10px;
        }

        .brand-icon {
            width: 30px;
            height: 30px;
            display: grid;
            place-items: center;
            color: #ffffff;
            background: var(--primary);
            border-radius: 8px;
            box-shadow: 0 5px 14px rgba(47, 111, 237, .22);
            font-size: 18px;
            font-weight: 800;
        }

        .app-subtitle {
            margin-top: 5px;
            color: var(--text-secondary);
            font-size: 13px;
            line-height: 1.45;
        }

        .header-health {
            min-height: 42px;
            margin-top: 3px;
            display: flex;
            align-items: center;
            justify-content: center;
            gap: 8px;
            color: var(--text-primary);
            background: var(--card-bg);
            border: 1px solid var(--border-color);
            border-radius: 10px;
            font-size: 13px;
            font-weight: 600;
        }

        .header-health span {
            width: 8px;
            height: 8px;
            border-radius: 999px;
            background: var(--success);
        }

        .stats-panel {
            display: grid;
            grid-template-columns: repeat(5, minmax(0, 1fr));
            margin: 0 0 16px;
            overflow: hidden;
            border: 1px solid var(--border-color);
            border-radius: 14px;
            background: var(--card-bg);
            box-shadow: var(--v9-shadow);
        }

        .stat-item {
            min-height: 76px;
            padding: 12px 10px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 6px;
            border-right: 1px solid var(--border-color);
        }

        .stat-item:last-child {
            border-right: 0;
        }

        .stat-label {
            margin-bottom: 4px;
            color: var(--text-secondary);
            font-size: 13px;
            white-space: nowrap;
        }

        .stat-value {
            color: var(--text-primary);
            font-size: 23px;
            line-height: 1.1;
            font-weight: 700;
        }

        .stat-icon {
            width: 30px;
            height: 30px;
            display: grid;
            place-items: center;
            flex: 0 0 30px;
            color: var(--primary);
            background: var(--primary-light);
            border-radius: 9px;
            font-size: 17px;
            font-weight: 700;
        }

        .result-console-card {
            padding: 16px 18px 18px !important;
        }

        .query-result-card-title {
            padding: 7px 0 12px !important;
            border: 0 !important;
            border-radius: 0 !important;
            color: var(--text-primary) !important;
            font-size: 18px !important;
            font-weight: 650 !important;
        }

        .compact-empty-state {
            min-height: 132px !important;
            margin: 8px 0 0 !important;
            padding: 24px !important;
            border-radius: 12px !important;
            background: #f8fafc !important;
            border: 1px dashed var(--border-hover) !important;
            box-shadow: none !important;
        }

        .query-empty-result,
        .query-failure-state {
            display: flex;
            flex-direction: column;
            gap: 7px;
            margin: 12px 0;
            padding: 18px;
            border-radius: 12px;
            font-size: 14px;
            line-height: 1.6;
        }

        .query-empty-result {
            color: #92400e;
            background: var(--warning-light);
            border: 1px solid #fde68a;
        }

        .query-failure-state {
            color: #991b1b;
            background: var(--danger-light);
            border: 1px solid #fecaca;
        }

        .query-empty-result strong,
        .query-failure-state strong {
            font-size: 16px;
        }

        .system-status-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            padding-bottom: 12px;
            border-bottom: 1px solid var(--border-color);
        }

        .status-success {
            display: inline-flex;
            align-items: center;
            gap: 7px;
            color: var(--success);
            font-size: 12px;
            font-weight: 650;
        }

        .status-success i {
            width: 8px;
            height: 8px;
            border-radius: 999px;
            background: var(--success);
        }

        .status-kv-list {
            padding-top: 8px;
        }

        .status-health-line {
            padding: 12px 0 8px;
            border-bottom: 1px solid var(--border-color);
        }

        .status-gear {
            color: var(--text-secondary);
            font-size: 15px;
        }

        .status-kv-list > div {
            min-height: 32px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 12px;
            color: var(--text-secondary);
            font-size: 13px;
        }

        .status-kv-list strong {
            color: var(--text-primary);
            font-size: 13px;
            font-weight: 550;
            text-align: right;
            overflow-wrap: anywhere;
        }

        .compact-timeline-empty {
            min-height: 92px;
        }

        .tech-node strong {
            display: flex !important;
            justify-content: space-between;
            gap: 8px;
        }

        .tech-node strong em {
            color: var(--text-secondary);
            font-size: 12px;
            font-style: normal;
            font-weight: 500;
        }

        .timeline-total {
            margin-top: 12px;
            padding: 10px 12px;
            border-radius: 9px;
            color: var(--primary);
            background: var(--primary-light);
            font-size: 13px;
            font-weight: 650;
        }

        .chat-scroll-shell {
            max-height: none !important;
            overflow: visible !important;
        }

        div[data-testid="stTextArea"] textarea {
            min-height: 115px !important;
            max-height: 180px !important;
            resize: vertical !important;
            padding: 14px 16px !important;
            border: 1px solid #dbe2ea !important;
            border-radius: 10px !important;
            background: #ffffff !important;
            color: var(--text-primary) !important;
            font-size: 15px !important;
            line-height: 1.6 !important;
        }

        div[data-testid="stTextArea"] textarea:focus {
            border-color: var(--primary) !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, .12) !important;
        }

        div[data-testid="stSelectbox"] > div > div {
            min-height: 42px;
            border-radius: 10px;
            border-color: var(--border-color);
            background: var(--card-bg);
        }

        .hero-console,
        .qa-console-card,
        .result-console-card,
        .system-status-card,
        .technical-panel,
        .auxiliary-panel-stack {
            border-color: var(--border-color) !important;
            border-radius: 14px !important;
            background: var(--card-bg) !important;
            box-shadow: var(--v9-shadow) !important;
        }

        div[data-testid="stForm"] .stButton > button[kind="primary"],
        div[data-testid="stForm"] button[type="submit"],
        div[data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"] {
            min-height: 44px !important;
            border-radius: 9px !important;
            border-color: var(--primary) !important;
            background: var(--primary) !important;
            color: #ffffff !important;
            box-shadow: none !important;
            transition: background .2s ease, transform .2s ease !important;
        }

        div[data-testid="stForm"] .stButton > button[kind="primary"]:hover,
        div[data-testid="stForm"] button[type="submit"]:hover,
        div[data-testid="stForm"] [data-testid="stBaseButton-primaryFormSubmit"]:hover {
            background: var(--primary-hover) !important;
            transform: translateY(-1px);
        }

        div[data-testid="stForm"] button:disabled {
            background: #bfdbfe !important;
            border-color: #bfdbfe !important;
            color: #ffffff !important;
            cursor: not-allowed !important;
            transform: none !important;
            opacity: 1 !important;
        }

        .runtime-summary {
            min-width: 250px;
        }

        .workspace-title {
            margin: 0 !important;
            padding: 16px 18px 4px !important;
            border: 0 !important;
            border-radius: 0 !important;
            background: transparent !important;
            box-shadow: none !important;
        }

        .query-char-count {
            position: relative;
            z-index: 2;
            margin: -29px 10px 9px 0;
            color: var(--text-secondary);
            font-size: 12px;
            text-align: right;
            pointer-events: none;
        }

        .qa-console-card {
            margin-bottom: 16px !important;
            padding-top: 2px !important;
        }

        [data-testid="stMarkdownContainer"]:has(> .qa-console-card:empty),
        [data-testid="stMarkdownContainer"]:has(> .result-console-card:empty),
        [data-testid="stMarkdownContainer"]:has(> .auxiliary-panel-stack:empty) {
            display: none !important;
        }

        .stats-panel {
            margin-top: 0 !important;
            margin-bottom: 16px !important;
            min-height: 90px;
        }

        [data-testid="stSidebar"] {
            background: #ffffff !important;
            border-right: 1px solid var(--border-color) !important;
            box-shadow: none !important;
        }

        [data-testid="stSidebar"] .stButton > button {
            min-height: 36px !important;
            padding: .48rem .65rem !important;
            border-radius: 9px !important;
            box-shadow: none !important;
        }

        button:focus-visible,
        input:focus-visible,
        textarea:focus-visible {
            outline: 3px solid rgba(37, 99, 235, .16) !important;
            outline-offset: 1px !important;
        }

        @media (max-width: 1440px) {
            .main .block-container {
                padding-left: 20px !important;
                padding-right: 20px !important;
            }

            .app-subtitle {
                max-width: 720px;
            }

            [data-testid="stPopover"] > button {
                min-height: 42px !important;
                padding-left: .55rem !important;
                padding-right: .55rem !important;
                white-space: nowrap !important;
            }

            [data-testid="stPopover"] button p {
                white-space: nowrap !important;
                font-size: 12px !important;
            }
        }

        @media (max-width: 1180px) {
            .right-status-shell {
                position: static;
                margin-top: .85rem;
            }
        }

        @media (max-width: 1100px) {
            .main .block-container {
                padding-left: 16px !important;
                padding-right: 16px !important;
            }

            .app-brand {
                font-size: 22px;
            }

            .badge-row {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }

            .technical-panel {
                position: static;
                margin-top: 1rem;
            }

            .product-detail-card {
                flex-direction: column;
            }

            .product-card-image-col {
                flex-basis: auto;
            }
        }

        @media (max-width: 760px) {
            .block-container {
                padding-left: .85rem;
                padding-right: .85rem;
            }

            .hero h1 {
                font-size: 1.65rem;
            }

            .badge-row {
                grid-template-columns: 1fr;
            }

            .status-badge {
                min-height: 76px;
            }

            .product-card-specs {
                grid-template-columns: 1fr;
            }

            .stats-panel {
                grid-template-columns: 1fr;
            }

            .stat-item,
            .stat-item:nth-child(2n) {
                border-right: 0;
                border-bottom: 1px solid var(--border-color);
            }

            .stat-item:last-child {
                border-bottom: 0;
            }
        }

        @media (max-width: 900px) {
            [data-testid="stHorizontalBlock"]:has(.right-status-shell)
            > [data-testid="stColumn"]:last-child {
                display: none !important;
            }

            [data-testid="stHorizontalBlock"]:has(.right-status-shell)
            > [data-testid="stColumn"]:first-child {
                flex: 1 1 100% !important;
                width: 100% !important;
            }

            .stats-panel {
                grid-template-columns: repeat(2, minmax(0, 1fr));
            }

            .stat-item:nth-child(2n) {
                border-right: 0;
            }
        }

        </style>
        """,
        unsafe_allow_html=True,
    )

    # Sidebar expand button: st.markdown renders button (strips onclick), components.html wires up handler
    st.markdown(
        '<div id="sidebar-expand-btn">☰</div>',
        unsafe_allow_html=True,
    )
    import streamlit.components.v1 as components
    components.html(
        "<script>"
        "var b=window.parent.document.getElementById('sidebar-expand-btn');"
        "if(b){b.onclick=function(){"
        "var p=window.parent.document;"
        "var t=p.querySelector('[data-testid=stExpandSidebarButton]')||p.querySelector('button[data-testid=collapsedControl]');"
        "if(t)t.click();"
        "}}"
        "</script>",
        height=0,
    )


def render_sidebar(st, source_mode: str = "demo"):
    official_mode = source_mode == "official"
    st.sidebar.title("灵感问题")
    st.sidebar.caption("按业务类型选择样例，点击后填入输入框，再由你确认发送。")
    groups = OFFICIAL_QUESTION_GROUPS if official_mode else SIDEBAR_QUESTION_GROUPS
    selected = next(iter(groups.values()))[0]
    for group_name, questions in groups.items():
        st.sidebar.markdown(
            f'<div class="sidebar-group-title">{group_name}</div>',
            unsafe_allow_html=True,
        )
        for index, question in enumerate(questions):
            key = f"try_{group_name}_{index}"
            if st.sidebar.button(question, width="stretch", key=key):
                select_example_question(st.session_state, source_mode, question)

    st.sidebar.divider()
    st.sidebar.subheader("数据库状态")
    db_path = ensure_official_database() if official_mode else ensure_database()
    st.sidebar.success("官方8表样例库已就绪" if official_mode else "SQLite 数据库已就绪")
    st.sidebar.code(str(db_path), language="text")

    st.sidebar.divider()
    st.sidebar.subheader("答辩截图建议")
    if official_mode:
        st.sidebar.write("建议截图：动态Schema、多条件SQL、三表JOIN、AST校验与耗时。")
    else:
        st.sidebar.write("建议依次截图：多轮对话、流式回答、SQL 详情、SQL 安全校验。")
    return selected


def render_top_mode_bar(st):
    return read_mode_settings(st)


def read_mode_settings(st):
    has_key = bool(deepseek_api_key())
    enable_llm = bool(st.session_state.get("enable_llm_setting", has_key)) if has_key else False
    llm_strategy = st.session_state.get("llm_strategy_setting", "fallback")
    answer_mode = st.session_state.get("answer_mode_setting", "fast")
    return enable_llm, llm_strategy, answer_mode


def render_data_source_switch(st):
    st.markdown('<div class="system-status-card">', unsafe_allow_html=True)
    st.markdown('<div class="tech-title">数据源</div>', unsafe_allow_html=True)
    st.radio(
        "数据源",
        options=["demo", "official"],
        format_func=lambda value: "演示商品库" if value == "demo" else "官方赛题库",
        horizontal=True,
        key="data_source_setting",
        label_visibility="collapsed",
    )
    st.markdown("</div>", unsafe_allow_html=True)


def _on_data_source_change() -> None:
    persist_query_draft(
        st.session_state,
        st.session_state.get("data_source_setting", "demo"),
    )
    apply_source_selection(st.session_state)


def render_strategy_settings(st, official_mode: bool) -> None:
    has_key = bool(deepseek_api_key())
    enable_llm, _, _ = read_mode_settings(st)
    if official_mode:
        st.info("官方模式使用动态Schema、本地/缓存快路径、Flash主查与Pro一次修复。")
    enable_llm = st.toggle(
        "DeepSeek 智能模式",
        value=True if official_mode and has_key else enable_llm,
        disabled=official_mode or not has_key,
        key="enable_llm_setting",
    )
    if has_key and enable_llm and not official_mode:
        st.radio(
            "调用策略",
            options=["fallback", "always"],
            format_func=lambda value: "规则优先（推荐）" if value == "fallback" else "DeepSeek 优先",
            horizontal=True,
            key="llm_strategy_setting",
        )
        st.radio(
            "回答速度",
            options=["fast", "polished"],
            format_func=lambda value: "极速回答（推荐）" if value == "fast" else "精修回答",
            horizontal=True,
            key="answer_mode_setting",
        )
    elif not has_key:
        st.caption("未检测到DEEPSEEK_API_KEY，本地规则和预测缓存仍可用。")


def render_runtime_summary(st, source_mode: str) -> None:
    official_mode = source_mode == "official"
    has_key = bool(deepseek_api_key())
    enable_llm, llm_strategy, answer_mode = read_mode_settings(st)
    model = deepseek_model() if official_mode and has_key else (
        INTERACTIVE_DEEPSEEK_MODEL if has_key and enable_llm else "local-rule"
    )
    strategy = "动态Schema" if official_mode else (
        "规则优先" if llm_strategy == "fallback" else "DeepSeek 优先"
    )
    cache_key = "official_query_cache" if official_mode else "query_cache"
    message_key = "official_messages" if official_mode else "messages"
    turns = len(st.session_state.get(message_key, []))
    if not official_mode:
        turns //= 2
    st.markdown(
        f"""
        <div class="status-kv-list runtime-summary">
          <div><span>模型</span><strong>{escape(model)}</strong></div>
          <div><span>查询策略</span><strong>{strategy}</strong></div>
          <div><span>响应模式</span><strong>{'极速回答' if answer_mode == 'fast' else '精修回答'}</strong></div>
          <div><span>数据库</span><strong>{'官方赛题库' if official_mode else '演示商品库'}</strong></div>
          <div><span>缓存命中</span><strong>{len(st.session_state.get(cache_key, {}))}</strong></div>
          <div><span>对话轮数</span><strong>{turns}</strong></div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_app_header(st, source_mode: str) -> None:
    title_col, source_col, actions_col = st.columns([0.60, 0.20, 0.20], gap="small")
    with title_col:
        st.markdown(
            """
            <div class="app-header-copy">
              <div class="brand-line"><span class="brand-icon">▧</span><div class="app-brand">NL2SQL 商品问答系统</div></div>
              <div class="app-subtitle">自然语言查询商品、库存、价格和销售数据 · 低时延 · 多表查询 · 可解释 SQL</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with source_col:
        st.selectbox(
            "数据源",
            options=["demo", "official"],
            format_func=lambda value: "演示商品库" if value == "demo" else "官方赛题库",
            key="data_source_selector",
            on_change=_on_data_source_change,
            label_visibility="collapsed",
        )
    with actions_col:
        health_col, settings_col = st.columns([1.45, .75], gap="small")
        with health_col:
            st.markdown(
                '<div class="header-health"><span></span>系统正常</div>',
                unsafe_allow_html=True,
            )
        with settings_col:
            with st.popover("设置"):
                render_strategy_settings(st, official_mode=source_mode == "official")


def render_system_status(
    st,
    result=None,
    db_path: Path | None = None,
    official_mode: bool = False,
):
    has_key = bool(deepseek_api_key())
    enable_llm, llm_strategy, answer_mode = read_mode_settings(st)
    if official_mode and has_key:
        primary = deepseek_model()
        if "flash" in primary:
            model_tag = f"{primary} + Pro修复"
        else:
            model_tag = primary
    else:
        model_tag = INTERACTIVE_DEEPSEEK_MODEL if has_key and enable_llm else "local-rule"
    strategy_tag = "动态Schema" if official_mode else (
        "规则优先" if llm_strategy == "fallback" else "DeepSeek 优先"
    )
    answer_tag = "极速回答" if answer_mode == "fast" else "精修回答"

    st.markdown('<div class="right-status-shell">', unsafe_allow_html=True)
    database_label = "官方赛题库" if official_mode else "演示商品库"
    cache_count = len(
        st.session_state.get("official_query_cache" if official_mode else "query_cache", {})
    )
    turns = (
        len(st.session_state.get("official_messages", []))
        if official_mode
        else len(st.session_state.get("messages", [])) // 2
    )
    cache_hit = 1 if result is not None and getattr(result, "from_cache", False) else 0
    st.markdown(
        f"""
        <div class="system-status-card">
          <div class="system-status-head">
            <div class="tech-title">系统状态</div>
            <span class="status-gear">⚙</span>
          </div>
          <div class="status-health-line"><span class="status-success"><i></i>系统运行正常</span></div>
          <div class="status-kv-list">
            <div><span>模型</span><strong>{escape(model_tag)}</strong></div>
            <div><span>查询策略</span><strong>{escape(strategy_tag)}</strong></div>
            <div><span>响应模式</span><strong>{escape(answer_tag)}</strong></div>
            <div><span>数据库</span><strong>{database_label}</strong></div>
            <div><span>缓存状态</span><strong>已启用</strong></div>
            <div><span>查询轮数</span><strong>{turns}</strong></div>
            <div><span>缓存命中</span><strong>{cache_hit}</strong></div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    render_technical_panel(st, result, db_path if not official_mode else None)
    st.markdown("</div>", unsafe_allow_html=True)


def _deprecated_render_top_mode_bar_content(st):
    has_key = bool(deepseek_api_key())
    llm_strategy = "fallback"
    answer_mode = "fast"
    enable_llm = has_key
    model_tag = INTERACTIVE_DEEPSEEK_MODEL if has_key and enable_llm else "local-rule"
    strategy_tag = "规则优先" if llm_strategy == "fallback" else "DeepSeek 优先"
    answer_tag = "极速回答" if answer_mode == "fast" else "精修回答"
    st.markdown(
        f"""
        <div class="top-mode-panel compact-mode-panel">
          <div>
            <div class="top-mode-title">运行模式</div>
            <div class="top-mode-caption">默认本地规则优先，保证低时延；需要时可打开详细设置。</div>
          </div>
          <div class="mode-tags">
            <span class="mode-tag">{model_tag}</span>
            <span class="mode-tag muted-tag">{strategy_tag}</span>
            <span class="mode-tag muted-tag">{answer_tag}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.popover("调整运行策略", use_container_width=True):
        enable_llm = st.toggle("DeepSeek 智能模式", value=has_key, disabled=not has_key)
        if has_key:
            configured_model = deepseek_model()
            st.caption(f"交互模型：{INTERACTIVE_DEEPSEEK_MODEL}")
            if configured_model != INTERACTIVE_DEEPSEEK_MODEL:
                st.caption(f".env 配置：{configured_model}；网页演示自动使用 flash 提速。")
            if enable_llm:
                llm_strategy = st.radio(
                    "调用策略",
                    options=["fallback", "always"],
                    format_func=lambda v: "规则优先（推荐）" if v == "fallback" else "DeepSeek 优先（演示）",
                    horizontal=True,
                )
                answer_mode = st.radio(
                    "回答速度",
                    options=["fast", "polished"],
                    format_func=lambda v: "极速回答（推荐）" if v == "fast" else "精修回答（打字机效果）",
                    horizontal=True,
                )
                if llm_strategy == "fallback":
                    st.caption("规则引擎能答就用本地，答不了才调 DeepSeek。")
                else:
                    st.caption("每次都先让 DeepSeek 解析 SQL。精修回答带流式打字效果。")
        else:
            st.caption("未检测到 DEEPSEEK_API_KEY，当前仅使用本地规则引擎。")
    return enable_llm, llm_strategy, answer_mode


def render_hero(st, official_mode: bool = False):
    if official_mode:
        title = "NL2SQL 官方赛题工作台"
        description = "8 张官方数据表 · 560 维商品属性 · 混合低时延路由 · 支持多表JOIN、聚合、子查询"
        tags = ("流式输出", "多表JOIN", "AST校验")
        sync_text = "Flash 主查 + Pro 修复 · 200验证 · 613测试"
    else:
        title = "NL2SQL 商品问答系统"
        description = "面向商品客服场景的低时延数据问答工作台，支持自然语言生成 SQL、多表查询和推荐解释。"
        tags = ("低时延", "多表查询", "可解释 SQL")
        sync_text = "数据已同步：今日 12:00"
    st.markdown(
        f"""
        <div class="hero hero-console">
          <div>
            <div class="version-pill">{sync_text}</div>
            <h1>{title}</h1>
            <p>{description}</p>
          </div>
          <div class="hero-tags">
            <span>{tags[0]}</span>
            <span>{tags[1]}</span>
            <span>{tags[2]}</span>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_data_badges(st, db_path: Path):
    overview = database_overview(db_path)
    total = sum(row["记录数"] for row in overview)
    business_total = sum(row["记录数"] for row in business_table_overview(db_path))
    render_stats_panel(
        st,
        [
            ("商品总量", total, "◇"),
            ("手机", overview[0]["记录数"], "▯"),
            ("笔记本", overview[1]["记录数"], "▱"),
            ("耳机", overview[2]["记录数"], "∩"),
            ("业务记录", business_total, "▤"),
        ],
    )


def render_stats_panel(st, items: list[tuple[str, object, str]]) -> None:
    if len(items) != 5:
        raise ValueError("统一数据概览栏必须包含5项")
    st.markdown(build_stats_panel_html(items), unsafe_allow_html=True)


def build_stats_panel_html(items: list[tuple[str, object, str]]) -> str:
    cells = "".join(
        '<div class="stat-item">'
        f'<div><div class="stat-label">{escape(str(label))}</div>'
        f'<div class="stat-value">{escape(str(value))}</div></div>'
        f'<div class="stat-icon" aria-hidden="true">{escape(icon)}</div>'
        "</div>"
        for label, value, icon in items
    )
    return f'<div class="stats-panel">{cells}</div>'


def render_data_overview(st, db_path: Path):
    overview = database_overview(db_path)
    total = sum(row["记录数"] for row in overview)
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("商品总量", total)
    c2.metric("手机", overview[0]["记录数"])
    c3.metric("笔记本", overview[1]["记录数"])
    c4.metric("耳机", overview[2]["记录数"])
    with st.expander("查看数据库概览", expanded=False):
        st.dataframe(overview, width="stretch", hide_index=True)
        st.write("V3 新增业务表")
        st.dataframe(business_table_overview(db_path), width="stretch", hide_index=True)


def render_multitable_demo(st):
    with st.expander("V3 多表查询演示问题", expanded=False):
        st.write("这些问题会使用 `sales_report` 或 `inventory` 表，部分问题会和商品信息表进行 JOIN。")
        cols = st.columns(2)
        for index, question in enumerate(MULTITABLE_QUESTIONS):
            with cols[index % 2]:
                st.markdown(f"- {question}")


def render_pipeline(st, result=None):
    st.subheader("算法流水线")
    cols = st.columns(3)
    runtime = {
        "问题分类": result.parsed.query_type if result else "等待查询",
        "表结构匹配": result.parsed.table if result else "等待查询",
        "字段匹配": result.parsed.field or "无" if result else "等待查询",
        "SQL 生成": "已生成" if result else "等待查询",
        "SQL 安全校验": "通过" if result and is_safe_select(result.sql) else "等待查询",
        "结果回复": f"{len(result.rows)} 条结果" if result and not result.error else "等待查询",
    }
    for index, step in enumerate(PIPELINE_STEPS):
        with cols[index % 3]:
            st.markdown(
                f"""
                <div class="pipeline-card">
                  <strong>{step["title"]}</strong>
                  <span>{step["desc"]}</span>
                  <div class="muted" style="margin-top:.65rem;">当前：{runtime[step["title"]]}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_technical_panel(st, result=None, db_path: Path | None = None):
    if result is None:
        st.markdown(
            """
            <div class="technical-panel compact-timeline-empty">
              <div class="tech-title">技术流程时间线</div>
              <div class="tech-subtitle">查询完成后，这里将展示 NL2SQL 的关键处理步骤。</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    timings = result.timings if hasattr(result, "timings") else {}
    timeline_steps = [
        ("理解用户问题", ("parse_and_sql", "table_recall"), "分析问题意图与实体"),
        ("提取查询条件", ("parse_and_sql", "table_recall"), "提取商品类别、价格等条件"),
        ("生成 SQL", ("llm_sql", "sql_generation"), "生成并校验只读SQL"),
        ("执行数据库查询", ("database", "cache"), "在当前数据源执行SQL"),
        ("整理自然语言回答", ("answer",), "生成摘要与结构化结果"),
    ]
    st.markdown(
        """
        <div class="technical-panel">
          <div class="tech-title">技术流程时间线</div>
          <div class="tech-subtitle">本次查询的真实处理节点与耗时。</div>
        """,
        unsafe_allow_html=True,
    )
    for index, (title, keys, description) in enumerate(timeline_steps, start=1):
        elapsed = next((timings[key] for key in keys if key in timings), None)
        elapsed_text = f"{elapsed} ms" if elapsed is not None else "—"
        st.markdown(
            f"""
            <div class="tech-node active">
              <div class="tech-dot">✓</div>
              <div>
                <strong>{title}<em>{elapsed_text}</em></strong>
                <span>{description}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    total = timings.get("total")
    if total is not None:
        st.markdown(f'<div class="timeline-total">总耗时：{total} ms</div>', unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)


def render_official_badges(st):
    catalog = _cached_official_catalog()
    validation_count = len(load_jsonl(DEFAULT_OFFICIAL_VALIDATION_PATH))
    test_count = len(load_jsonl(DEFAULT_OFFICIAL_TEST_PATH))
    metric_path = Path(__file__).resolve().parent / "output" / "prediction_val_flash_metrics_200.json"
    metrics = load_official_metrics(metric_path)
    first_token = metrics.get("first_token", {})
    flash_p50 = f"{first_token['p50']:.2f}s" if first_token else "暂无"
    flash_p95 = f"{first_token['p95']:.2f}s" if first_token else "暂无"
    render_stats_panel(
        st,
        [
            ("数据表", f"{len(catalog.tables)} 表", "▦"),
            ("商品属性", f"{sum(len(table.columns) for table in catalog.tables)} 维", "Σ"),
            ("首Token P50", flash_p50, "↯"),
            ("首Token P95", flash_p95, "◷"),
            ("候选表召回", "100.0%", "↔"),
        ],
    )


def render_official_workspace(st, answer_mode: str = "fast"):
    st.session_state.setdefault("official_messages", [])
    st.session_state.setdefault("last_official_result", None)
    st.session_state.setdefault(mode_key("official", "query_text"), "")
    engine = build_official_engine(answer_mode)

    st.markdown('<div class="qa-console-card">', unsafe_allow_html=True)
    prepare_query_draft(st.session_state, "official")
    with st.form("official_chat_form", clear_on_submit=False):
        st.markdown(
            """
            <div class="workspace-title">
              <div><strong>官方8表问答工作台</strong>
              <span class="muted">Flash 主查询 → AST 校验 + 样例库试执行 → 失败时自动切换 Pro 修复一次。</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        question = st.text_area(
            "官方问题输入",
            placeholder="请输入商品问题，例如：查询支持主动降噪且续航较长的耳机…",
            label_visibility="collapsed",
            key=current_query_widget_key(st.session_state, "official"),
            height=96,
        )
        persist_query_draft(st.session_state, "official")
        st.markdown(f'<div class="query-char-count">{len(question)} / 500</div>', unsafe_allow_html=True)
        hint_col, col_clear, col_btn = st.columns([5, .9, 1])
        with hint_col:
            st.caption("支持多轮追问 · Ctrl + Enter 发送")
        with col_clear:
            clear_clicked = st.form_submit_button("🗑️ 清空", use_container_width=True)
        with col_btn:
            submitted = st.form_submit_button(
                "发送", use_container_width=True, type="primary"
            )

    if clear_clicked:
        st.session_state.official_messages = []
        st.session_state.last_official_result = None
        st.rerun()
    query = question.strip() if submitted and question.strip() else ""
    if query:
        if engine is None:
            st.error("官方赛题库需要在 .env 中配置 DEEPSEEK_API_KEY。")
        else:
            # Official query cache — skip API for identical questions
            official_cache = st.session_state.setdefault("official_query_cache", {})
            cache_key = (query, answer_mode)
            if cache_key in official_cache:
                result = official_cache[cache_key]
                result.from_cache = True
            else:
                # Streaming query with progressive stage display
                status_placeholder = st.empty()
                answer_placeholder = st.empty()
                answer_buffer: list[str] = []
                result = None
                for event in engine.ask_stream(query):
                    stage = event["stage"]
                    if stage == "table_recall":
                        tables = event.get("tables", ())
                        status_placeholder.info(f"🔍 已召回 {len(tables)} 张候选表：{', '.join(tables[:4])} …")
                    elif stage == "sql_ready":
                        ft = event.get("first_token_s")
                        sl = event.get("sql_latency_s")
                        ft_str = f"首Token {ft:.2f}s" if ft else ""
                        sl_str = f"SQL {sl:.2f}s" if sl else ""
                        route = event.get("route", "")
                        route_tag = {"local": "🚀 本地", "cache": "⚡ 缓存", "model": "🤖 Flash"}.get(route, "")
                        timing_str = f" · {route_tag} · {ft_str} · {sl_str}" if (ft or sl) else f" · {route_tag}"
                        repair = f" · 🔧 修复 {event.get('repair_count', 0)} 次" if event.get("repair_count") else ""
                        status_placeholder.info(f"📝 SQL 已生成{timing_str}{repair}")
                    elif stage == "database_done":
                        rc = event.get("row_count", 0)
                        status_placeholder.info(f"📊 数据库查询完成 · {rc} 条结果")
                    elif stage == "answer_token":
                        answer_buffer.append(event["token"])
                        answer_placeholder.markdown(
                            f'<div class="streaming-answer">{"".join(answer_buffer)}<span class="cursor-blink">▌</span></div>',
                            unsafe_allow_html=True,
                        )
                    elif stage == "done":
                        result = event["result"]
                        status_placeholder.empty()
                        answer_placeholder.empty()
                    elif stage == "error":
                        status_placeholder.error(f"查询失败：{event.get('error', '未知错误')}")
                if result is None:
                    st.error("查询未返回结果，请重试。")
                else:
                    official_cache[cache_key] = result
            if result is not None:
                st.session_state.official_messages.append({"question": query, "result": result})
                st.session_state.last_official_result = result

        # 成功发送后递增 revision 以清空输入框（复用灵感问题的机制）
        if submitted and query:
            revision_key = mode_key("official", "query_revision")
            st.session_state[revision_key] = int(st.session_state.get(revision_key, 0)) + 1
            fill_query_draft(st.session_state, "official", "")
            st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown('<div class="result-console-card">', unsafe_allow_html=True)
    messages = st.session_state.official_messages
    report_lines = ["# NL2SQL 官方赛题查询报告", ""]
    for item in messages:
        report_lines.extend(
            [
                f"## {item['question']}",
                "",
                item["result"].answer,
                "",
                "```sql",
                item["result"].sql,
                "```",
                "",
            ]
        )
    render_result_header(
        st,
        "查询结果",
        messages[-1]["result"].answer if messages else "",
        "\n".join(report_lines).encode("utf-8") if messages else None,
        "NL2SQL官方赛题查询报告.md",
        "official_result",
    )
    container = st.container()
    with container:
        if not messages:
            render_initial_query_state(st, official_mode=True)
        for message in reversed(messages):
            result = message["result"]
            with st.chat_message("user"):
                st.markdown(message["question"])
            with st.chat_message("assistant"):
                if result.error:
                    render_query_failure_state(st, result.answer)
                else:
                    st.markdown(result.answer)
                    if result.rows:
                        st.dataframe(result.rows, width="stretch", hide_index=True)
                    else:
                        render_empty_result_state(st)
                if result.sql:
                    with st.expander("查看生成的 SQL、字段解释与执行流程", expanded=False):
                        sql_tab, field_tab, execution_tab = st.tabs(
                            ["生成 SQL", "字段解释", "执行信息"]
                        )
                        with sql_tab:
                            st.code(result.sql, language="sql")
                        with field_tab:
                            st.write(f"查询表：{', '.join(result.tables)}")
                            st.caption(
                                f"路由：{result.route} · 置信度："
                                f"{result.confidence if result.confidence is not None else '未提供'}"
                            )
                        with execution_tab:
                            st.dataframe(timing_rows(result), width="stretch", hide_index=True)
    st.markdown("</div>", unsafe_allow_html=True)
    return engine, st.session_state.get("last_official_result")


def render_official_overview(st):
    catalog = _cached_official_catalog()
    with st.expander("官方赛题数据与Schema概览", expanded=False):
        st.dataframe(
            [
                {
                    "数据表": table.name,
                    "字段数": len(table.columns),
                    "主要字段": "、".join(table.column_names[:10]),
                }
                for table in catalog.tables
            ],
            width="stretch",
            hide_index=True,
        )
        st.info("官方验证集200题，测试集613题；当前网页连接的是每表20行开发样例库。")


def render_official_support_panels(st, result=None):
    render_official_overview(st)
    render_algorithm_notes(st)
    parsed = getattr(result, "parsed", None) if result else None
    official_tables = getattr(result, "tables", ()) if result else ()
    runtime = {
        "问题分类": parsed.query_type if parsed else ("官方复杂查询" if result else "等待查询"),
        "表结构匹配": parsed.table if parsed else (", ".join(official_tables) if official_tables else "等待查询"),
        "字段匹配": (parsed.field or "无") if parsed else ("AST字段校验通过" if result and not result.error else "等待查询"),
        "SQL 生成": "已生成" if result else "等待查询",
        "结果解释": f"{len(result.rows)} 条结果 · SQL安全通过" if result and not result.error and is_safe_select(result.sql) else "等待查询",
    }
    for index, step in enumerate(TECH_TIMELINE_STEPS, start=1):
        active = " active" if result else " is-waiting"
        st.markdown(
            f"""
            <div class="tech-node{active}">
              <div class="tech-dot">{index}</div>
              <div>
                <strong>{step["title"]}</strong>
                <span>{step["desc"]}<br>当前：{runtime[step["title"]]}</span>
              </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    if result:
        with st.expander("本次 SQL 解释", expanded=False):
            for step in explain_sql(result.sql, getattr(result, "params", ())):
                st.markdown(f"- {step}")
        rows = timing_rows(result)
        if rows:
            with st.expander("阶段耗时", expanded=False):
                st.dataframe(rows, width="stretch", hide_index=True)
    st.markdown("</div>", unsafe_allow_html=True)


def _is_single_product_card(result) -> bool:
    if result is None:
        return False
    if result.error:
        return False
    if not result.rows or len(result.rows) != 1:
        return False
    if not result.parsed.product_name:
        return False
    return True


def _resolve_image(image_url: str) -> str:
    """Convert local image to base64 data URI, or generate SVG placeholder, or return URL as-is."""
    if not image_url:
        return ""
    if image_url.startswith("http"):
        return image_url

    img_path = Path(__file__).resolve().parent / image_url
    if img_path.exists():
        try:
            data = img_path.read_bytes()
            ext = img_path.suffix.lower()
            mime = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}.get(ext.lstrip("."), "image/jpeg")
            return f"data:{mime};base64,{base64.b64encode(data).decode()}"
        except Exception:
            pass

    # Generate SVG placeholder when file not found
    model_name = Path(image_url).stem
    model_name = model_name.replace("_", " ").replace("phone_info ", "").replace("laptop_info ", "").replace("earphone_info ", "")
    # Simple hash for color
    color_idx = hash(image_url) % 12
    colors = ["#2563eb","#7c3aed","#059669","#dc2626","#ea580c","#0891b2",
              "#4f46e5","#ca8a04","#0d9488","#9333ea","#b91c1c","#1e293b"]
    bg = colors[color_idx]
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 300"><rect width="300" height="300" fill="{bg}"/><text x="150" y="140" text-anchor="middle" fill="white" font-size="18" font-family="sans-serif">{escape(model_name)}</text><text x="150" y="170" text-anchor="middle" fill="rgba(255,255,255,0.7)" font-size="12" font-family="sans-serif">商品图片</text></svg>'
    return "data:image/svg+xml;charset=utf-8," + svg.replace(" ", "%20").replace("<", "%3C").replace(">", "%3E").replace('"', "'").replace("#", "%23").replace("\n", "")


def _score_bar_class(score: float) -> str:
    """Return CSS class for score bar color: high (>0.7), mid (0.4-0.7), low (<0.4)."""
    if score >= 0.7:
        return "high"
    if score >= 0.4:
        return "mid"
    return "low"


def _dim_cell_class(score: float) -> str:
    """Return CSS class for dimension table cell: score-hi/md/lo."""
    if score >= 0.7:
        return "score-hi"
    if score >= 0.4:
        return "score-md"
    return "score-lo"


def _format_battery(table: str, row: dict) -> str:
    """Format battery field based on product type."""
    if table == "phone_info":
        cap = row.get("battery_capacity", "?")
        return f"电池 {cap}mAh"
    if table == "earphone_info":
        life = row.get("battery_life", "?")
        return f"续航 {life}小时"
    return ""


def _build_real_specs(table: str, row: dict) -> str:
    """Build real-world specs string from product data."""
    parts = []
    if table == "phone_info":
        if row.get("chip"):
            parts.append(f"芯片 {row['chip']}")
        storage = row.get("storage", "")
        if storage:
            parts.append(storage)
    elif table == "laptop_info":
        if row.get("cpu"):
            parts.append(f"处理器 {row['cpu']}")
        mem = row.get("memory", "")
        if mem:
            parts.append(f"内存 {mem}")
    elif table == "earphone_info":
        nc = row.get("noise_cancelling", "")
        if nc:
            parts.append(f"{'主动降噪' if nc == '是' else '无主动降噪'}")
    stock = row.get("stock", "")
    if stock != "":
        parts.append(f"库存 {stock}件")
    return " · ".join(parts)


_modal_counter = 0


def _build_modal_detail(row: dict, table: str, scene: str, rank: int, chk_id: str = "") -> str:
    """Build HTML for a single product detail modal content."""
    icons = {"phone_info": "📱", "laptop_info": "💻", "earphone_info": "🎧"}
    icon = icons.get(table, "📦")
    model = escape(str(row.get("model_name", "?")))
    brand = escape(str(row.get("brand", "")))
    price = row.get("price", "?")
    score = row.get("_score_total", 0)
    bar_class = _score_bar_class(score)

    # Build specs rows
    specs = []
    if table == "phone_info":
        if row.get("chip"):
            specs.append(("芯片", escape(str(row["chip"]))))
        if row.get("battery_capacity"):
            specs.append(("电池", f"{row['battery_capacity']}mAh"))
        if row.get("storage"):
            specs.append(("存储", escape(str(row["storage"]))))
    elif table == "laptop_info":
        if row.get("cpu"):
            specs.append(("处理器", escape(str(row["cpu"]))))
        if row.get("memory"):
            specs.append(("内存", escape(str(row["memory"]))))
    elif table == "earphone_info":
        if row.get("battery_life"):
            specs.append(("续航", f"{row['battery_life']}小时"))
        nc = row.get("noise_cancelling", "")
        specs.append(("降噪", "支持" if nc == "是" else "不支持"))

    if row.get("rating"):
        specs.append(("评分", f"{row['rating']} / 5"))
    if row.get("sales") or row.get("sales_volume"):
        specs.append(("销量", str(row.get("sales") or row.get("sales_volume", ""))))
    if row.get("stock") != "":
        specs.append(("库存", f"{row['stock']}件"))

    specs_html = "".join(
        f'<div class="modal-spec-item">'
        f'<span class="modal-spec-label">{escape(label)}</span>'
        f'<span class="modal-spec-value">{value}</span>'
        f'</div>'
        for label, value in specs
    )

    reason_text = explain_recommendation(row, scene)
    reason_tags = "".join(
        f'<span class="reason-tag">{tag}</span>'
        for tag in reason_text.split("、")
    )

    return f"""
    <label class="scored-modal-close" for="{chk_id}">&times;</label>
    <div class="modal-product-icon">{icon}</div>
    <div class="modal-product-name">{model}</div>
    <div style="text-align:center"><span class="modal-product-brand">{brand}</span></div>
    <div class="modal-product-price">¥{price}</div>
    <div class="modal-specs-grid">{specs_html}</div>
    <div class="modal-score-section">
        <div class="score-bar-wrap">
            <div class="score-bar-track">
                <div class="score-bar-fill {bar_class}" style="width:{score * 100:.0f}%"></div>
            </div>
            <span class="score-bar-label">综合 {score:.0%}</span>
        </div>
    </div>
    <div class="modal-reason-section">{reason_tags}</div>
    """


def scored_recommend_html(result) -> str:
    """Generate HTML for scored_recommend results: scene badge + clickable cards with CSS-only modal."""
    rows = result.rows
    if not rows:
        return ""

    global _modal_counter
    prefix = f"_srm{_modal_counter}"
    _modal_counter += 1

    value = result.parsed.value or {}
    scene = value.get("scene", "general") if isinstance(value, dict) else "general"
    table = result.parsed.table
    emoji = SCENE_EMOJI.get(scene, "🎯")
    scene_label = SCENE_LABELS.get(scene, "通用推荐")
    scene_desc = SCENE_DESC.get(scene, "")

    parts = [
        f'<div class="scene-badge">'
        f'<span class="scene-emoji">{emoji}</span> '
        f'检测到「{scene_label}」场景 — {scene_desc}'
        f'</div>'
    ]

    for i, row in enumerate(rows):
        rank = i + 1
        rank_class = f"r{rank}" if rank <= 3 else "rx"
        model = escape(str(row.get("model_name", "?")))
        price = row.get("price", "?")
        score = row.get("_score_total", 0)
        score_pct = f"{score:.0%}"
        bar_class = _score_bar_class(score)
        chk_id = f"{prefix}_p{i}"

        # Real specs line
        battery_str = _format_battery(table, row)
        specs_str = _build_real_specs(table, row)
        real_parts = []
        if battery_str:
            real_parts.append(battery_str)
        if specs_str:
            real_parts.append(specs_str)
        specs_html = " · ".join(real_parts)

        # Recommendation reason tags
        reason_text = explain_recommendation(row, scene)
        reason_tags = "".join(
            f'<span class="reason-tag">{tag}</span>'
            for tag in reason_text.split("、")
        )

        # Card inner content (without outer wrapper)
        card_inner = (
            f'<span class="scored-card-rank {rank_class}">#{rank}</span>'
            f'<div class="scored-card-body">'
            f'<span class="card-title">{model}</span>'
            f'<span class="card-price">¥{price}</span>'
            f'<div class="real-specs"><span>{specs_html}</span></div>'
            f'<div class="score-bar-wrap">'
            f'<div class="score-bar-track">'
            f'<div class="score-bar-fill {bar_class}" style="width:{score * 100:.0f}%"></div>'
            f'</div>'
            f'<span class="score-bar-label">综合得分 {score_pct}</span>'
            f'</div>'
            f'<div class="reason-tags">{reason_tags}</div>'
            f'</div>'
        )

        # Modal detail content
        modal_detail = _build_modal_detail(row, table, scene, rank, chk_id)

        # Single card root: checkbox + label(card) + overlay
        root = (
            f'<div class="scored-modal-root">'
            f'<input type="checkbox" id="{chk_id}" class="scored-modal-chk">'
            f'<label for="{chk_id}" class="scored-card">{card_inner}</label>'
            f'<div class="scored-modal-overlay">'
            f'<label for="{chk_id}" class="modal-backdrop"></label>'
            f'<div class="scored-modal-content">{modal_detail}</div>'
            f'</div>'
            f'</div>'
        )
        parts.append(root)

    return "\n".join(parts)


def _build_weight_distro_html(scene: str) -> str:
    """Build HTML weight distribution bar for the given scene."""
    weights = SCENE_PROFILES.get(scene, SCENE_PROFILES["general"])
    dim_order = ["price", "performance", "battery", "rating", "sales", "stock"]
    dim_colors = ["#2563eb", "#7c3aed", "#059669", "#ea580c", "#0891b2", "#4f46e5"]

    rows = ['<div class="weight-distro">',
            f'<div class="wd-title">权重分配（{SCENE_LABELS.get(scene, "通用")}场景）</div>']
    for dim, color in zip(dim_order, dim_colors):
        w = weights.get(dim, 0)
        pct = f"{w:.0%}"
        label = WEIGHT_LABELS.get(dim, dim)
        rows.append(
            f'<div class="weight-row">'
            f'<span class="wr-label">{label}</span>'
            f'<div class="wr-bar">'
            f'<div class="wr-fill" style="width:{w * 100:.0f}%;background:{color};"></div>'
            f'</div>'
            f'<span class="wr-pct">{pct}</span>'
            f'</div>'
        )
    rows.append('</div>')
    return "\n".join(rows)


def _build_dim_table_html(rows: list[dict]) -> str:
    """Build HTML dimension score comparison table."""
    dims = ["_score_price", "_score_perf", "_score_battery",
            "_score_rating", "_score_sales", "_score_stock"]
    headers = ["商品", "价格分", "性能分", "续航分", "评分分", "销量分", "库存分", "综合"]

    html = ['<table class="dim-table"><thead><tr>']
    for h in headers:
        html.append(f'<th>{h}</th>')
    html.append('</tr></thead><tbody>')

    for row in rows:
        model = escape(str(row.get("model_name", "?")[:12]))
        html.append(f'<tr><td>{model}</td>')
        for dim in dims:
            val = row.get(dim, 0)
            cls = _dim_cell_class(val)
            html.append(f'<td><span class="{cls}">{val:.2f}</span></td>')
        total = row.get("_score_total", 0)
        cls = _dim_cell_class(total)
        html.append(f'<td><span class="{cls}">{total:.0%}</span></td>')
        html.append('</tr>')
    html.append('</tbody></table>')
    return "\n".join(html)


def product_detail_card_html(result) -> str:
    row = result.rows[0] if result.rows else {}
    table = result.parsed.table
    info = SCHEMA_MAP.get(table)
    display_name = info.display_name if info else "商品"

    img_url = _resolve_image(result.image_url or "")
    model_name = escape(str(row.get("model_name", "")))

    spec_items = []

    if "price" in row:
        spec_items.append(("价格", f"¥{row['price']:,}"))

    if result.chip:
        spec_items.append(("芯片", escape(result.chip)))
    elif table == "laptop_info" and row.get("cpu"):
        spec_items.append(("处理器", escape(str(row["cpu"]))))

    if "storage" in row:
        spec_items.append(("存储", escape(str(row["storage"]))))
    if "memory" in row:
        spec_items.append(("内存", escape(str(row["memory"]))))

    if "battery_capacity" in row:
        spec_items.append(("电池", f"{row['battery_capacity']}mAh"))
    if "battery_life" in row:
        spec_items.append(("续航", f"{row['battery_life']}小时"))

    specs = result.extended_specs or {}
    if specs.get("weight"):
        spec_items.append(("重量", escape(str(specs["weight"]))))
    screen_size = specs.get("screen_size", "")
    if screen_size and screen_size != "不适用":
        spec_items.append(("屏幕", escape(str(screen_size))))
    if specs.get("color_options"):
        spec_items.append(("颜色", escape(str(specs["color_options"]))))
    if specs.get("release_date"):
        spec_items.append(("上市时间", escape(str(specs["release_date"]))))
    if specs.get("warranty"):
        spec_items.append(("保修", escape(str(specs["warranty"]))))
    if specs.get("connectivity"):
        spec_items.append(("连接", escape(str(specs["connectivity"]))))

    if "stock" in row:
        stock_val = row["stock"]
        status = "有货" if stock_val > 0 else "无货"
        spec_items.append(("库存", f"{stock_val}件 ({status})"))
    if "noise_cancelling" in row:
        spec_items.append(("降噪", "支持" if row["noise_cancelling"] == "是" else "不支持"))

    specs_html = "".join(
        f'<div class="spec-item">'
        f'<span class="spec-label">{escape(label)}</span>'
        f'<span class="spec-value">{value}</span>'
        f'</div>'
        for label, value in spec_items
    )

    fallback_icons = {"phone_info": "📱", "laptop_info": "💻", "earphone_info": "🎧"}
    fallback = fallback_icons.get(table, "📦")
    stock_value = row.get("stock")
    if isinstance(stock_value, (int, float)):
        stock_class = "in-stock" if stock_value > 0 else "out-stock"
        stock_text = f"{stock_value} 件库存" if stock_value > 0 else "暂无库存"
    else:
        stock_class = "unknown-stock"
        stock_text = "库存待查询"

    return f"""
    <div class="product-detail-card">
      <div class="product-card-answer">{escape(result.answer)}</div>
      <div class="product-card-main">
        <div class="product-card-image-col">
          <div class="product-card-image-wrapper">
            <div class="product-card-image-fallback">{fallback}</div>
            <img src="{escape(img_url)}" alt="{model_name}"
                 onerror="this.style.display='none'"
                 class="product-card-image" />
          </div>
        </div>
        <div class="product-card-specs-col">
          <div class="product-card-header">
            <div>
              <h3 class="product-card-name">{model_name}</h3>
              <span class="product-card-brand">{escape(str(row.get("brand", "")))}</span>
              <span class="product-card-category">{escape(display_name)}</span>
            </div>
            <span class="stock-pill {stock_class}">{escape(stock_text)}</span>
          </div>
          <div class="product-card-specs">
            {specs_html}
          </div>
        </div>
      </div>
    </div>
    """


def render_query_result(st, result):
    if result.error:
        st.error(result.error)
        return

    if result.rows:
        if _is_single_product_card(result):
            st.markdown(
                product_detail_card_html(result),
                unsafe_allow_html=True,
            )
        elif (result.parsed and
              getattr(result.parsed, "query_type", "") == "scored_recommend"):
            st.markdown(
                scored_recommend_html(result),
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                answer_card_html(
                    result.answer,
                    len(result.rows),
                    result.from_cache,
                    is_safe_select(result.sql),
                    getattr(result, "elapsed_ms", None),
                ),
                unsafe_allow_html=True,
            )
        left, right = st.columns([1.12, .88])
        with left:
            st.markdown('<div class="section-label">生成 SQL</div>', unsafe_allow_html=True)
            st.code(result.sql, language="sql")
            if result.params:
                st.caption("参数化查询参数")
                st.code(str(result.params), language="text")

        with right:
            st.markdown('<div class="section-label">解析信息</div>', unsafe_allow_html=True)
            st.markdown(
                f"""
                <div class="analysis-grid">
                  <div class="analysis-item">
                    <div class="analysis-label">问题分类</div>
                    <div class="analysis-value">{escape(result.parsed.query_type)}</div>
                  </div>
                  <div class="analysis-item">
                    <div class="analysis-label">匹配表</div>
                    <div class="analysis-value">{escape(result.parsed.table)}</div>
                  </div>
                  <div class="analysis-item">
                    <div class="analysis-label">匹配字段</div>
                    <div class="analysis-value">{escape(result.parsed.field or "无")}</div>
                  </div>
                  <div class="analysis-item">
                    <div class="analysis-label">缓存命中</div>
                    <div class="analysis-value">{"是" if result.from_cache else "否"}</div>
                  </div>
                  <div class="analysis-item">
                    <div class="analysis-label">回答来源</div>
                    <div class="analysis-value">{escape(result.source)}</div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

        st.markdown('<div class="query-result-title">查询结果</div>', unsafe_allow_html=True)
        st.dataframe(result.rows, width="stretch", hide_index=True)
    else:
        st.markdown(f'<div class="empty-answer">{escape(result.answer)}</div>', unsafe_allow_html=True)


def render_waiting_result(st):
    st.markdown(
        """
        <div class="waiting-answer">
          <strong>等待查询</strong><br>
          输入问题并点击按钮后，这里会优先显示自然语言答案；下方同步展示生成 SQL、解析信息和结果表。
        </div>
        """,
        unsafe_allow_html=True,
    )
    left, right = st.columns([1.12, .88])
    with left:
        st.markdown('<div class="section-label">生成 SQL</div>', unsafe_allow_html=True)
        st.code("-- 等待生成 SQL", language="sql")
    with right:
        st.markdown('<div class="section-label">解析信息</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="analysis-grid">
              <div class="analysis-item">
                <div class="analysis-label">问题分类</div>
                <div class="analysis-value">等待查询</div>
              </div>
              <div class="analysis-item">
                <div class="analysis-label">匹配表</div>
                <div class="analysis-value">等待查询</div>
              </div>
              <div class="analysis-item">
                <div class="analysis-label">匹配字段</div>
                <div class="analysis-value">等待查询</div>
              </div>
              <div class="analysis-item">
                <div class="analysis-label">缓存命中</div>
                <div class="analysis-value">等待查询</div>
              </div>
              <div class="analysis-item">
                <div class="analysis-label">回答来源</div>
                <div class="analysis-value">等待查询</div>
              </div>
            </div>
            """,
        unsafe_allow_html=True,
    )


def build_chat_export_markdown(messages: list[dict]) -> str:
    """Build a Markdown report from the current chat messages."""
    if not messages:
        return "# NL2SQL 查询报告\n\n暂无查询记录。\n"

    lines = [
        "# NL2SQL 查询报告",
        "",
        "## 报告说明",
        "",
        "本报告由 NL2SQL 商品问答系统根据当前页面对话记录自动生成，包含用户问题、自然语言回答、SQL 语句和查询结果摘要。",
        "",
    ]

    pair_index = 1
    for index in range(0, len(messages), 2):
        user_msg = messages[index] if index < len(messages) else {}
        assistant_msg = messages[index + 1] if index + 1 < len(messages) else {}

        lines.extend(
            [
                f"## 第 {pair_index} 轮问答",
                "",
                "### 用户问题",
                "",
                str(user_msg.get("content", "")),
                "",
                "### 系统回答",
                "",
                str(assistant_msg.get("content", "")).replace("<br>", "\n"),
                "",
            ]
        )

        sql = assistant_msg.get("sql")
        if sql:
            lines.extend(["### 生成 SQL", "", "```sql", str(sql), "```", ""])

        parsed_summary = assistant_msg.get("parsed_summary")
        if parsed_summary:
            lines.extend(["### 解析摘要", "", str(parsed_summary), ""])

        timings = assistant_msg.get("timings") or []
        if timings:
            lines.extend(["### 阶段耗时", ""])
            for row in timings:
                stage = row.get("阶段") or row.get("stage") or row.get("name") or "阶段"
                elapsed = row.get("耗时") or row.get("elapsed_ms") or row.get("duration") or ""
                lines.append(f"- {stage}: {elapsed}")
            lines.append("")

        rows = assistant_msg.get("rows") or []
        if rows:
            lines.extend(["### 查询结果摘要", "", f"返回记录数：{len(rows)}", ""])

        pair_index += 1

    return "\n".join(lines).strip() + "\n"


def render_chat_export_tools(st):
    messages = st.session_state.get("messages", [])
    if not messages:
        return

    report = build_chat_export_markdown(messages)
    st.download_button(
        "下载问答报告",
        data=report.encode("utf-8"),
        file_name="NL2SQL查询报告.md",
        mime="text/markdown",
        key="download_chat_report",
        use_container_width=False,
    )


def render_initial_query_state(st, official_mode: bool = False) -> None:
    examples = (
        "可查询空调、电脑多表、数码相机、耳机和电动车。"
        if official_mode
        else "可查询商品价格、库存、品牌、销量和补货情况。"
    )
    st.markdown(
        f"""
        <div class="chat-empty-state compact-empty-state">
          <strong>开始一次商品查询</strong>
          <span>{examples}</span>
          <span>从左侧选择示例会先填入输入框，确认后再点击发送。</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_result_state(st) -> None:
    st.markdown(
        """
        <div class="query-empty-result">
          <strong>未找到符合条件的商品</strong>
          <span>可以尝试提高价格范围、更换商品类别或减少筛选条件。</span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_query_failure_state(st, error: str) -> None:
    st.markdown(
        """
        <div class="query-failure-state">
          <strong>查询未完成</strong>
          <span>请修改问题中的商品条件后重新生成。</span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    with st.expander("查看错误详情", expanded=False):
        st.code(str(error), language="text")


def render_result_header(
    st,
    title: str,
    answer_text: str = "",
    report_data: bytes | None = None,
    report_name: str = "NL2SQL查询报告.md",
    key_prefix: str = "result",
) -> None:
    title_col, copy_col, download_col = st.columns([5, 1.1, 1.25], gap="small")
    with title_col:
        st.markdown(
            f'<div class="query-result-card-title">{escape(title)}</div>',
            unsafe_allow_html=True,
        )
    with copy_col:
        copied = st.button(
            "复制答案",
            key=f"{key_prefix}_copy_answer",
            disabled=not bool(answer_text),
            use_container_width=True,
        )
        if copied:
            import streamlit.components.v1 as components

            components.html(
                f"<script>navigator.clipboard.writeText({json.dumps(answer_text)});</script>",
                height=0,
            )
            st.caption("已复制")
    with download_col:
        st.download_button(
            "下载报告",
            data=report_data or b"",
            file_name=report_name,
            mime="text/markdown",
            key=f"{key_prefix}_download_report",
            disabled=report_data is None,
            use_container_width=True,
        )


def render_chat_workspace(
    st,
    selected_question: str,
    enable_llm: bool = False,
    llm_strategy: str = "fallback",
    answer_mode: str = "fast",
):
    """Render the chat-based Q&A interface with streaming support."""

    # -- session state init ------------------------------------------
    st.session_state.setdefault("conversation", ConversationHistory())
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("last_query_result", None)
    st.session_state.setdefault(mode_key("demo", "query_text"), "")

    # -- build engine -----------------------------------------------
    db_path = ensure_database()
    llm_client = build_llm_client() if enable_llm else None
    engine = ProductQAEngine(
        db_path,
        llm_client=llm_client,
        enable_llm=bool(llm_client and enable_llm),
        llm_polish=bool(llm_client and enable_llm and answer_mode == "polished"),
        llm_strategy=llm_strategy,
    )

    st.markdown('<div class="qa-console-card">', unsafe_allow_html=True)

    # -- chat input (fixed, above all messages) -------------------------
    prepare_query_draft(st.session_state, "demo")
    with st.form("chat_form", clear_on_submit=False):
        st.markdown(
            """
            <div class="workspace-title">
              <div><strong>问答工作台</strong>
              <span class="muted">输入商品价格、库存、推荐、销量或统计类问题，系统将为你生成 SQL 并返回结果。</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        prompt_text = st.text_area(
            "问题输入",
            placeholder="请输入商品问题，例如：价格低于 3000 元的手机有哪些？",
            label_visibility="collapsed",
            key=current_query_widget_key(st.session_state, "demo"),
            height=96,
        )
        persist_query_draft(st.session_state, "demo")
        st.markdown(f'<div class="query-char-count">{len(prompt_text)} / 500</div>', unsafe_allow_html=True)
        hint_col, col_clear, col_btn = st.columns([5, .9, 1])
        with hint_col:
            st.caption("支持多轮追问 · Ctrl + Enter 发送")
        with col_clear:
            clear_clicked = st.form_submit_button("🗑️ 清空", use_container_width=True)
        with col_btn:
            submitted = st.form_submit_button(
                "发送", use_container_width=True, type="primary"
            )

    if clear_clicked:
        st.session_state.messages = []
        st.session_state.conversation.clear()
        st.session_state.last_query_result = None
        st.rerun()

    if submitted and prompt_text and prompt_text.strip():
        _process_chat_query(
            st, prompt_text.strip(), engine, enable_llm, llm_strategy, answer_mode
        )
        # 成功发送后递增 revision 以清空输入框（复用灵感问题的机制）
        revision_key = mode_key("demo", "query_revision")
        st.session_state[revision_key] = int(st.session_state.get(revision_key, 0)) + 1
        fill_query_draft(st.session_state, "demo", "")
        st.rerun()

    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown('<div class="result-console-card">', unsafe_allow_html=True)

    # -- chat history (scrollable, newest pair first) --------------------
    msgs = st.session_state.messages
    latest_answer = msgs[-1].get("content", "") if msgs else ""
    report = build_chat_export_markdown(msgs).encode("utf-8") if msgs else None
    render_result_header(
        st,
        "查询结果",
        latest_answer,
        report,
        "NL2SQL查询报告.md",
        "demo_result",
    )
    st.markdown('<div class="chat-scroll-shell">', unsafe_allow_html=True)
    chat_container = st.container()
    with chat_container:
        if not msgs:
            render_initial_query_state(st, official_mode=False)
        # Reverse in pairs: newest Q&A pair at top, each pair: question then answer
        for i in range(len(msgs) - 2, -1, -2):
            user_msg = msgs[i]
            assistant_msg = msgs[i + 1]
            with st.chat_message("user"):
                st.markdown(user_msg["content"])
            with st.chat_message("assistant"):
                if assistant_msg.get("error"):
                    render_query_failure_state(st, assistant_msg["content"])
                else:
                    st.markdown(assistant_msg["content"], unsafe_allow_html=True)
                if (assistant_msg.get("query_type") == "scored_recommend"
                        and assistant_msg.get("scene")
                        and assistant_msg.get("rows")):
                    with st.expander("查看权重分配与维度评分对比", expanded=False):
                        st.markdown(
                            _build_weight_distro_html(assistant_msg["scene"]),
                            unsafe_allow_html=True,
                        )
                        st.markdown("**维度评分对比**")
                        st.markdown(
                            _build_dim_table_html(assistant_msg["rows"]),
                            unsafe_allow_html=True,
                        )
                if assistant_msg.get("sql"):
                    rows_data = assistant_msg.get("rows")
                    if rows_data:
                        st.dataframe(rows_data, width="stretch", hide_index=True)
                    else:
                        render_empty_result_state(st)
                    with st.expander("查看生成的 SQL、字段解释与执行流程", expanded=False):
                        sql_tab, field_tab, execution_tab = st.tabs(
                            ["生成 SQL", "字段解释", "执行信息"]
                        )
                        with sql_tab:
                            st.code(assistant_msg["sql"], language="sql")
                        with field_tab:
                            for step in assistant_msg.get("sql_explanation", []):
                                st.markdown(f"- {step}")
                            parsed = assistant_msg.get("parsed_summary", "")
                            if parsed:
                                st.caption(parsed)
                        with execution_tab:
                            if assistant_msg.get("timings"):
                                st.dataframe(
                                    assistant_msg["timings"],
                                    width="stretch",
                                    hide_index=True,
                                )

    st.markdown("</div>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)
    return engine, st.session_state.get("last_query_result")


def _process_chat_query(
    st,
    question: str,
    engine: ProductQAEngine,
    enable_llm: bool,
    llm_strategy: str,
    answer_mode: str,
):
    """Process a chat query: store user msg, run query, store result.

    Rendering is handled entirely by the chat-history container below,
    so we never render anything inline here (avoids duplication).
    """
    st.session_state.messages.append({"role": "user", "content": question})

    has_llm = enable_llm and engine.llm_client is not None
    polish_enabled = has_llm and answer_mode == "polished"

    if polish_enabled and hasattr(engine.llm_client, "polish_answer_stream"):
        # --- streaming mode (inline placeholder needed for live effect) ---
        with st.chat_message("assistant"):
            placeholder = st.empty()
            status_placeholder = st.empty()
            full_answer = ""
            last_sql = ""
            last_parsed = None
            last_rows = None

            for event in engine.ask_stream(
                question, st.session_state.conversation
            ):
                stage = event["stage"]
                if stage in ("parsing", "sql_generating", "executing", "llm_calling"):
                    status_placeholder.caption(event.get("message", ""))
                elif stage == "sql_generated":
                    last_sql = event.get("sql", "")
                    last_parsed = event.get("parsed")
                elif stage == "executed":
                    last_rows = event.get("rows", [])
                elif stage == "error":
                    placeholder.error(event["message"])
                    full_answer = event["message"]
                    break
                elif stage == "streaming":
                    full_answer += event.get("delta", "")
                    placeholder.markdown(full_answer + "▌")
                elif stage == "done":
                    result = event.get("result")
                    if result:
                        last_sql = result.sql
                        last_parsed = result.parsed
                        last_rows = result.rows
                        if not full_answer:
                            full_answer = result.answer
                    break

            status_placeholder.empty()

            stream_result = locals().get("result", None)
            if _is_single_product_card(stream_result):
                card_html = product_detail_card_html(stream_result)
                display_content = full_answer + "\n\n" + card_html
                placeholder.markdown(display_content, unsafe_allow_html=True)
                _finalize_chat_response(
                    st, display_content, last_sql, last_parsed, last_rows, stream_result
                )
            elif (stream_result and
                  getattr(stream_result.parsed, "query_type", "") == "scored_recommend"):
                card_html = scored_recommend_html(stream_result)
                placeholder.markdown(card_html, unsafe_allow_html=True)
                _finalize_chat_response(
                    st, card_html, last_sql, last_parsed, last_rows, stream_result
                )
            else:
                placeholder.markdown(full_answer)
                _finalize_chat_response(
                    st, full_answer, last_sql, last_parsed, last_rows, stream_result
                )
    else:
        # --- non-streaming mode (no inline rendering) ---
        result = engine.ask_with_context(
            question, st.session_state.conversation
        )

        if _is_single_product_card(result):
            card_html = product_detail_card_html(result)
            _finalize_chat_response(st, card_html, result.sql, result.parsed, result.rows, result)
        elif (result.parsed and
              getattr(result.parsed, "query_type", "") == "scored_recommend"):
            card_html = scored_recommend_html(result)
            _finalize_chat_response(st, card_html, result.sql, result.parsed, result.rows, result)
        elif result.error:
            _finalize_chat_response(st, result.error, result.sql, result.parsed, result.rows, result)
        else:
            _finalize_chat_response(
                st, result.answer, result.sql, result.parsed, result.rows, result
            )


def _finalize_chat_response(
    st, answer: str, sql: str, parsed, rows, result=None
):
    """Store response in session state and show expandable details."""
    parsed_summary = ""
    if parsed:
        parsed_summary = (
            f"类型: {parsed.query_type}  ·  表: {parsed.table}"
            + (f"  ·  字段: {parsed.field}" if parsed.field else "")
        )

    query_type = getattr(parsed, "query_type", "") if parsed else ""
    scene = ""
    if query_type == "scored_recommend" and parsed:
        val = getattr(parsed, "value", {}) or {}
        scene = val.get("scene", "general") if isinstance(val, dict) else "general"

    msg = {
        "role": "assistant",
        "content": answer,
        "query_type": query_type,
        "scene": scene,
        "error": bool(getattr(result, "error", None)) if result else False,
    }
    if sql and "WHERE 1 = 0" not in sql:
        msg["sql"] = sql
        msg["parsed_summary"] = parsed_summary
        msg["sql_explanation"] = explain_sql(sql, getattr(result, "params", ()) if result else ())
        msg["timings"] = timing_rows(result) if result else []
        if rows:
            msg["rows"] = rows

    st.session_state.messages.append(msg)
    if parsed:
        st.session_state.last_query_result = type(
            "Result", (), {
                "sql": sql,
                "parsed": parsed,
                "rows": rows or [],
                "answer": answer,
                "from_cache": bool(getattr(result, "from_cache", False)) if result else False,
                "error": None,
                "source": "引擎",
                "timings": getattr(result, "timings", {}) if result else {},
            }
        )()


def render_algorithm_notes(st):
    with st.expander("课程算法说明：数据结构、复杂度与校验机制", expanded=True):
        tab1, tab2, tab3, tab4 = st.tabs(["核心数据结构", "复杂度分析", "错误校验", "数据来源"])

        with tab1:
            st.write("表结构字典 `schema_map`")
            st.dataframe(table_summary(), width="stretch", hide_index=True)
            st.write("字段别名表 `field_aliases`")
            st.json(FIELD_ALIASES)
            st.write("商品类型词典 `table_keywords`")
            st.json(TABLE_KEYWORDS)
            st.write("商品属性索引 `attribute_index`")
            st.json(ATTRIBUTE_INDEX)

        with tab2:
            st.dataframe(
                [
                    {"步骤": name, "时间复杂度": complexity, "说明": note}
                    for name, complexity, note in COMPLEXITY_ROWS
                ],
                width="stretch",
                hide_index=True,
            )
            st.info("空间复杂度主要来自 SQLite 商品数据库、别名词典、表结构字典和查询缓存，可概括为 O(n + t*m + q*r)。")

        with tab3:
            st.write("系统只执行参数化 SELECT 查询，拦截写入、删除和建表类 SQL。空结果会返回明确提示，不会让程序崩溃。")
            st.code("SELECT model_name, price FROM phone_info WHERE price < ?", language="sql")

        with tab4:
            st.write("商品基础参数参考品牌官网和公开规格页整理；库存、销量和部分价格为课程演示用模拟业务字段。")
            st.write("详细说明见 `docs/数据来源说明.md`。")


def render_v5_evaluation_center(st, db_path: Path):
    with st.expander("V5 评测中心：准确率、安全性与低时延指标", expanded=False):
        report = evaluate_cases(db_path, DEFAULT_EVAL_CASES)
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("评测问题", report["total"])
        c2.metric("通过率", f"{report['success_rate']}%")
        c3.metric("SQL安全通过", report["safe_sql_count"])
        c4.metric("平均耗时", f"{report['average_elapsed_ms']} ms")
        st.write("评测覆盖精确查询、条件筛选、多表查询、自由问法、规格查询和安全测试；默认走本地规则引擎，不消耗 DeepSeek API。")
        st.dataframe(report["cases"], width="stretch", hide_index=True)
        if report["failures"]:
            st.warning("存在未通过样例，建议作为下一轮优化目标。")
            st.dataframe(report["failures"], width="stretch", hide_index=True)
        else:
            st.success("当前内置评测样例全部通过。")


def main():
    import streamlit as st

    st.set_page_config(
        page_title="NL2SQL 商品问答系统",
        page_icon="🛒",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    load_css(st)
    default_source = os.environ.get("NL2SQL_DEFAULT_DATA_SOURCE", "demo")
    source_mode = initialize_ui_state(st.session_state, default_source)
    official_mode = source_mode == "official"
    st.session_state.setdefault("enable_llm_setting", bool(deepseek_api_key()))
    render_app_header(st, source_mode)
    selected_question = render_sidebar(st, source_mode=source_mode)
    db_path = ensure_official_database() if official_mode else ensure_database()
    enable_llm, llm_strategy, answer_mode = read_mode_settings(st)

    main_col, status_col = st.columns([0.68, 0.32], gap="medium")
    with main_col:
        if official_mode:
            render_official_badges(st)
            engine, result = render_official_workspace(st, answer_mode=answer_mode)
            st.markdown('<div class="auxiliary-panel-stack">', unsafe_allow_html=True)
            render_official_support_panels(st, result)
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            render_data_badges(st, db_path)
            engine, result = render_chat_workspace(
                st,
                selected_question,
                enable_llm=enable_llm,
                llm_strategy=llm_strategy,
                answer_mode=answer_mode,
            )
            st.markdown('<div class="auxiliary-panel-stack">', unsafe_allow_html=True)
            render_data_overview(st, db_path)
            render_v5_evaluation_center(st, db_path)
            render_multitable_demo(st)
            render_algorithm_notes(st)
            st.markdown("</div>", unsafe_allow_html=True)
    with status_col:
        render_system_status(st, result, db_path, official_mode=official_mode)


if __name__ == "__main__":
    main()
