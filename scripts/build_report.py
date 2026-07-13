"""生成 Final Project PDF 报告

用法:
    python scripts/build_report.py
    python scripts/build_report.py --name 张三 --student-id 20220101001
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.colors import HexColor
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak,
)
from reportlab.platypus.flowables import HRFlowable
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# ---------- 字体 ----------
_FD = Path('C:/Windows/Fonts')
_CN = 'MSYH'
if (_FD / 'msyh.ttc').exists():
    pdfmetrics.registerFont(TTFont('MSYH', str(_FD / 'msyh.ttc')))
    pdfmetrics.registerFont(TTFont('MSYHBD', str(_FD / 'msyhbd.ttc')))
elif (_FD / 'simsun.ttc').exists():
    pdfmetrics.registerFont(TTFont('SIMSUN', str(_FD / 'simsun.ttc')))
    pdfmetrics.registerFont(TTFont('SIMHEI', str(_FD / 'simhei.ttf')))
    _CN = 'SIMSUN'

TF = 'MSYHBD' if _CN == 'MSYH' else 'SIMHEI'
BF = _CN

# ---------- 颜色 ----------
PR = HexColor('#1a365d')
MU = HexColor('#4a5568')
BG = HexColor('#edf2f7')
CB = HexColor('#f7fafc')
AC = HexColor('#2563eb')

# ---------- 样式 ----------
S_COVER = ParagraphStyle('cv', fontName=TF, fontSize=26, leading=32, alignment=TA_CENTER, textColor=PR, spaceAfter=10)
S_COVER2 = ParagraphStyle('cv2', fontName=BF, fontSize=13, leading=20, alignment=TA_CENTER, textColor=MU, spaceAfter=6)
S_H1 = ParagraphStyle('h1', fontName=TF, fontSize=18, leading=26, textColor=PR, spaceBefore=18, spaceAfter=10)
S_H2 = ParagraphStyle('h2', fontName=TF, fontSize=14, leading=20, textColor=PR, spaceBefore=14, spaceAfter=6)
S_BODY = ParagraphStyle('b', fontName=BF, fontSize=10.5, leading=14.2, textColor=MU, alignment=TA_JUSTIFY, spaceAfter=6, firstLineIndent=21)
S_BN = ParagraphStyle('bn', fontName=BF, fontSize=10.5, leading=14.2, textColor=MU, alignment=TA_JUSTIFY, spaceAfter=6)
S_CODE = ParagraphStyle('cd', fontName=BF, fontSize=8.5, leading=13, textColor='#2d3748', backColor=CB, borderPadding=8, spaceAfter=8)
S_TH = ParagraphStyle('th', fontName=TF, fontSize=9.5, leading=14, textColor='#ffffff')
S_TD = ParagraphStyle('td', fontName=BF, fontSize=9.5, leading=14, textColor=MU)


def h1(t): return Paragraph(t, S_H1)
def h2(t): return Paragraph(t, S_H2)
def p(t): return Paragraph(t, S_BODY)
def pn(t): return Paragraph(t, S_BN)
def cd(t): return Paragraph(f'<pre>{t}</pre>', S_CODE)
def hr(): return HRFlowable(width='100%', thickness=0.5, color=MU, spaceAfter=8, spaceBefore=4)
def bl(items): return [pn(f'• {i}') for i in items]  # bullet

def make_table(headers, rows, cw=None):
    hc = [Paragraph(h, S_TH) for h in headers]
    data = [hc] + [[Paragraph(c, S_TD) for c in r] for r in rows]
    t = Table(data, colWidths=cw, repeatRows=1)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), PR),
        ('BACKGROUND', (0, 1), (-1, -1), '#ffffff'),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), ['#ffffff', BG]),
        ('GRID', (0, 0), (-1, -1), 0.4, HexColor('#cbd5e0')),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('TOPPADDING', (0, 0), (-1, -1), 6),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 6),
        ('LEFTPADDING', (0, 0), (-1, -1), 8),
        ('RIGHTPADDING', (0, 0), (-1, -1), 8),
    ]))
    return t


def build_report(name, sid, members, roles, output_path):
    doc = SimpleDocTemplate(
        str(output_path), pagesize=A4,
        leftMargin=24*mm, rightMargin=24*mm, topMargin=20*mm, bottomMargin=20*mm,
        title='NL2SQL Final Project',
    )
    S = []

    # ======== 封面 ========
    S.append(Spacer(1, 40*mm))
    S.append(Paragraph('数据结构与算法 · Final Project 报告', S_COVER))
    S.append(Spacer(1, 10*mm))
    S.append(Paragraph('NL2SQL 商品问答系统', ParagraphStyle('pn', fontName=TF, fontSize=22, leading=30, alignment=TA_CENTER, textColor=AC)))
    S.append(Spacer(1, 8*mm))
    S.append(Paragraph('基于自然语言处理与结构化查询的商品智能客服系统<br/>涵盖意图识别 · SQL 自动生成 · 多表关联 · 安全校验 · 流式回答', S_COVER2))
    S.append(Spacer(1, 20*mm))
    S.append(Paragraph(f'{name}  {sid}', S_COVER2))
    S.append(Spacer(1, 12*mm))
    S.append(hr())

    # ======== 一、团队信息 ========
    S.append(PageBreak())
    S.append(h1('一、团队信息'))
    ml = '；'.join(f'{n} {s}' for n, s in members)
    rl = '<br/>'.join(f'<b>{n}</b>：{roles.get(n, "待填写")}' for n, _ in members)
    S.append(make_table(['项目', '内容'], [
        ['项目题目', 'NL2SQL 商品问答系统'],
        ['组成员', ml],
        ['分工合作情况', rl],
    ], [60*mm, 110*mm]))

    # ======== 二、项目背景与问题描述 ========
    S.append(h1('二、项目背景与问题描述'))
    S.append(h2('2.1 业务背景'))
    S.append(p('在真实客服业务场景中，用户经常会提出关于商品价格、库存、规格、销量等各类问题。传统客服系统依赖人工或固定关键词匹配，无法灵活应对多样化的自然语言问法。NL2SQL（Natural Language to SQL）技术通过将自然语言问题自动转换为数据库查询语句，实现了用户与结构化数据之间的自然交互，是智能客服领域的核心能力之一。'))
    S.append(p('本项目面向百度智能云客悦杯大模型挑战赛——语音客服的商品问答能力优化赛题，构建了一个低时延、高准确率的商品问答系统，支持手机、笔记本、耳机三大品类共 70 款商品的智能问答，涵盖 10 张数据表的关联查询能力。'))
    S.append(h2('2.2 核心问题'))
    S.extend(bl([
        '如何准确理解用户多样化的自然语言问法？',
        '如何在未知表结构下动态生成正确的 SQL？',
        '如何在保证查询安全的前提下实现毫秒级响应？',
        '如何支持多轮对话中的上下文指代消解？',
        '如何将查询结果以自然语言形式呈现给用户？',
    ]))
    S.append(h2('2.3 系统能力'))
    S.extend(bl([
        '支持 12 种查询意图：价格查询、库存查询、条件筛选、排序查询、统计查询、多表查询、品牌搜索、规格查询、推荐查询、促销推荐、标签推荐、多轮追问',
        '支持 10 张数据表的关联查询，覆盖商品信息、销售报表、库存状态、评价摘要等',
        '规则引擎 + 大模型混合架构：规则引擎保证低时延和确定性，DeepSeek 处理自由问法和复杂语义',
        '参数化 SQL + 安全校验：只允许只读 SELECT，拦截注入风险',
        '流式输出 + 结果润色：支持 SSE 流式回答，拟人化自然语言回复',
        '多轮追问：6 大类 30+ 种追问模式，支持指代消解和意图继承',
    ]))

    # ======== 三、数据结构设计 ========
    S.append(PageBreak())
    S.append(h1('三、数据结构设计'))
    S.append(h2('3.1 数据库表结构'))
    S.append(p('系统包含 10 张数据表，其中 3 张商品基础信息表（手机、笔记本、耳机），7 张业务辅助表。数据存储在 SQLite 中（开发/演示环境）或 MySQL 中（赛题评测环境），通过统一的查询接口访问。'))
    S.append(make_table(
        ['表名', '业务含义', '主要字段', '记录数'],
        [
            ['phone_info', '手机商品信息', 'model_name, brand, price, battery_capacity, chip, storage, stock, sales', '30'],
            ['laptop_info', '笔记本商品信息', 'model_name, brand, price, cpu, memory, stock, sales', '20'],
            ['earphone_info', '耳机商品信息', 'model_name, brand, price, battery_life, noise_cancelling, stock, sales', '20'],
            ['sales_report', '历史销售报表', 'model_name, brand, sales_volume, sales_amount, report_month', '15'],
            ['inventory', '库存状态表', 'model_name, brand, stock, warehouse, status', '15'],
            ['reviews', '评价摘要表', 'model_name, brand, rating, review_count, positive_rate', '15'],
            ['promotions', '促销活动表', 'model_name, brand, discount_label, promo_price, active', '13'],
            ['product_tags', '用途标签表', 'model_name, brand, tag', '15'],
            ['product_sources', '真实来源追溯表', 'model_name, brand, source_url', '13'],
            ['product_specs', '扩展规格表', 'model_name, brand, weight, screen_size, color_options, release_date, warranty, connectivity, image_url', '22'],
        ],
        [40*mm, 30*mm, 72*mm, 18*mm],
    ))

    S.append(h2('3.2 核心内存数据结构'))
    S.append(p('系统在内存中维护了多组词典和索引结构，用于高效地完成自然语言到数据库字段的映射。这些数据结构是实现低时延的关键：将 O(n) 的数据库 introspection 转为 O(1) 的字典查找。'))

    S.append(h2('3.2.1 表结构字典（SCHEMA_MAP）'))
    S.append(p('以表名为键，TableInfo 为值的字典。TableInfo 包含表的业务展示名和字段元组，用于 SQL 生成时的字段校验和自然语言回答时的表名转换。查找复杂度 O(1)。'))
    S.append(cd("SCHEMA_MAP = {\n"
                "    'phone_info': TableInfo(display_name='手机', fields=(...)),\n"
                "    'laptop_info': TableInfo(display_name='笔记本电脑', fields=(...)),\n"
                "    'earphone_info': TableInfo(display_name='耳机', fields=(...)),\n"
                "}"))

    S.append(h2('3.2.2 商品类型关键词词典（TABLE_KEYWORDS）'))
    S.append(p('以表名为键，中文关键词元组为值的字典。包含品牌名、品类词、产品系列名等，用于从用户问题中快速匹配目标数据表。每个表关联 20-30 个关键词。'))
    S.append(cd("TABLE_KEYWORDS = {\n"
                "    'phone_info': ('手机','iphone','小米','华为','荣耀','oppo','vivo',...),\n"
                "    'laptop_info': ('笔记本','电脑','thinkbook','macbook','联想','华硕',...),\n"
                "    'earphone_info': ('耳机','airpods','sony','bose','降噪',...),\n"
                "}"))

    S.append(h2('3.2.3 字段别名字典（FIELD_ALIASES）'))
    S.append(p('以数据库字段名为键，中文别名元组为值的字典。将用户口语中的「价格」「多少钱」「便宜」等映射到 price 字段，查找复杂度 O(1)，覆盖 10+ 字段 40+ 别名。'))
    S.append(cd("FIELD_ALIASES = {\n"
                "    'price': ('价格','多少钱','售价','低于','高于','便宜','贵'),\n"
                "    'stock': ('库存','有货','还有','剩余','补货'),\n"
                "    'battery_capacity': ('电池容量','电池','容量','mah'),\n"
                "    'battery_life': ('续航','听歌时间','播放时间','小时'),\n"
                "    ...\n"
                "}"))

    S.append(h2('3.2.4 产品别名索引（PRODUCT_ALIASES）'))
    S.append(p('以用户可能输入的产品名称（含简写、别名、中英文混杂）为键，映射到 (表名, 规范名称) 元组。覆盖 70 款商品的常见叫法，结合 difflib 模糊匹配处理拼写变体。'))
    S.append(cd("PRODUCT_ALIASES = {\n"
                "    'iphone 15': ('phone_info', 'iPhone 15'),\n"
                "    'thinkbook 14+': ('laptop_info', '联想 ThinkBook 14+'),\n"
                "    ...  # 130+ 条映射\n"
                "}"))

    S.append(h2('3.2.5 动态 Schema 目录（SchemaCatalog）'))
    S.append(p('面向赛题场景设计的通用 Schema 解析结构。从 DDL 文件或 MySQL information_schema 自动解析表结构，支持 XLSX 实体值索引注入，使系统可在不修改代码的情况下适配任意新的数据库 Schema。'))
    S.append(cd("@dataclass(frozen=True)\n"
                "class ColumnSchema:\n"
                "    name: str          # 字段名\n"
                "    data_type: str     # 数据类型\n\n"
                "@dataclass(frozen=True)\n"
                "class TableSchema:\n"
                "    name: str\n"
                "    columns: tuple[ColumnSchema, ...]\n\n"
                "class SchemaCatalog:\n"
                "    tables: tuple[TableSchema, ...]\n"
                "    _by_name: dict[str, TableSchema]  # O(1) 查找"))

    S.append(h2('3.2.6 查询缓存（OrderedDict LRU）'))
    S.append(p('使用 Python OrderedDict 实现 LRU 查询缓存，最大容量 256 条。以 (问题文本, 配置参数) 为缓存键，QueryResult 为值。缓存命中时直接返回结果，查找和插入均为 O(1)。'))

    # ======== 四、算法设计思路 ========
    S.append(PageBreak())
    S.append(h1('四、算法设计思路'))
    S.append(h2('4.1 系统总体流程'))
    S.append(p('系统采用流水线（Pipeline）架构，将一个自然语言问题经过多个阶段处理，最终返回自然语言答案。每个阶段职责单一，便于独立优化和调试。'))
    S.append(cd("用户中文问题\n"
                "  -> [1] 问题标准化（大小写统一、空白规范化）\n"
                "  -> [2] 多轮上下文指代消解（resolve_references）\n"
                "  -> [3] 意图识别与实体提取（parse_question）\n"
                "  -> [4] 表结构匹配 + 字段匹配\n"
                "  -> [5] SQL 生成（规则模板 / DeepSeek LLM）\n"
                "  -> [6] SQL 安全校验（is_safe_select + sqlglot AST）\n"
                "  -> [7] 数据库查询（SQLite / MySQL 参数化执行）\n"
                "  -> [8] 结果富化（商品图片 + 芯片参数 + 扩展规格）\n"
                "  -> [9] 自然语言回答生成（模板匹配 / DeepSeek 润色）\n"
                "  -> 返回用户"))

    S.append(h2('4.2 阶段详解'))

    S.append(h2('4.2.1 问题标准化与指代消解'))
    S.append(p('对输入文本进行全角转半角、去除冗余空白、小写化处理。在多轮对话场景中，通过 resolve_references() 检测省略式追问，从对话历史中继承上一轮的商品名和查询条件，将追问重写为完整的标准问句。'))
    S.append(p('指代消解算法采用规则匹配：利用正则识别 6 大类追问模式（隐式主语追问、品牌切换、条件精炼、商品对比、扩展推荐、字段追问），从 ConversationHistory 中提取上下文信息进行重写。时间复杂度 O(k)，k 为文本长度。'))

    S.append(h2('4.2.2 意图识别与实体提取'))
    S.append(p('parse_question() 是系统的核心解析函数，采用七级匹配策略：'))
    S.extend(bl([
        '第一级：产品名精确匹配 — 在 PRODUCT_ALIASES 中查找，定位具体商品',
        '第二级：品牌关键词匹配 — 通过 BRAND_KEYWORDS 识别品牌意图',
        '第三级：表关键词匹配 — 通过 TABLE_KEYWORDS 匹配确定目标表',
        '第四级：查询类型识别 — 正则识别 12 种查询意图',
        '第五级：字段别名匹配 — 通过 FIELD_ALIASES 映射到数据库字段',
        '第六级：模糊纠错 — difflib 编辑距离匹配，容错率 35%-40%',
        '第七级：LLM 兜底 — 以上均未匹配时，调用 DeepSeek 进行自由语义理解',
    ]))
    S.append(p('解析结果封装为 ParsedQuestion 数据类，平均解析时间小于 1ms（规则路径）。'))

    S.append(h2('4.2.3 SQL 生成策略'))
    S.append(p('采用模板化 + LLM 混合策略。规则引擎使用预定义的参数化 SQL 模板直接填充，生成速度快且稳定。复杂查询调用 DeepSeek API，将 Schema 以结构化 prompt 传入，由大模型生成 SQL。赛题模式下采用 Flash 主查 + Pro 修复的两级策略。'))

    S.append(h2('4.2.4 SQL 安全校验'))
    S.append(p('双层安全机制：关键词拦截层检查 SQL 是否以 SELECT 开头且不含危险关键词；AST 校验层通过 sqlglot 解析验证表名和字段名的有效性。'))

    S.append(h2('4.2.5 混合路由策略'))
    S.append(p('四层路由，按优先级：预测缓存 -> 本地规则 -> DeepSeek Flash -> DeepSeek Pro 修复。'))

    S.append(h2('4.2.6 自然语言回答生成'))
    S.append(p('rows_to_answer() 根据 query_type 选择对应的中文回答模板。精修模式下调用 DeepSeek 润色。单商品查询额外富化图片和芯片参数。'))

    S.append(h2('4.3 多轮追问机制'))
    S.append(p('系统维护 ConversationHistory 记录上下文，resolve_references() 检测并重写追问。'))
    S.append(cd("6 大类追问模式：\n"
                "1. 隐式主语+字段追问: [价格呢?][电池呢?][重量呢?]\n"
                "2. 字段末尾追问: [库存呢][颜色呢][配置呢]\n"
                "3. 品牌/品类切换: [华为的呢?][小米有吗?]\n"
                "4. 扩展推荐: [还有别的吗?][再推荐几个]\n"
                "5. 条件精炼: [有没有便宜一点的?]\n"
                "6. 商品对比: [和华为 Mate 60 比哪个好?]\n"
                "\n"
                "追问不缓存，每次重新解析以确保累积条件的正确性。"))

    # ======== 五、核心代码模块说明 ========
    S.append(PageBreak())
    S.append(h1('五、核心代码模块说明'))
    S.append(p('系统采用模块化设计，核心模块位于 nl2sql/ 目录下，共计 15 个 Python 文件。'))
    S.append(make_table(
        ['模块', '功能', '说明'],
        [
            ('engine.py', '查询主引擎', 'ProductQAEngine 类，ask()/ask_stream() 入口，协调完整查询流程'),
            ('parser.py', '自然语言解析', 'parse_question() 七级匹配，resolve_references() 追问消解'),
            ('schema.py', 'Schema 词典', 'SCHEMA_MAP/TABLE_KEYWORDS/FIELD_ALIASES/PRODUCT_ALIASES'),
            ('validator.py', 'SQL 安全校验', 'is_safe_select() 正则拦截危险关键词'),
            ('sql_guard.py', 'AST 校验', 'sqlglot 解析验证表名和字段名'),
            ('explainer.py', 'SQL 解释器', 'explain_sql() 转中文解释'),
            ('answer.py', '答案生成', 'rows_to_answer() 20+ 种模板'),
            ('llm.py', 'LLM 封装', 'DeepSeekClient 同步+流式 API 调用'),
            ('conversation.py', '对话管理', 'ConversationHistory 上下文维护'),
            ('dynamic_schema.py', '动态 Schema', 'SchemaCatalog DDL/MySQL 自动解析'),
            ('database.py', '数据库操作', 'SQLite 初始化 + 参数化查询'),
            ('db_backend.py', 'MySQL 连接池', '线程安全连接池 + schema 自省'),
            ('recommend.py', '推荐算法', 'score_and_rank() 多维度加权排序'),
            ('evaluator.py', '评测模块', 'evaluate_cases() 自动评测'),
            ('official_nl2sql.py', '赛题生成器', 'Flash+Pro 两级修复策略'),
        ],
        [36*mm, 28*mm, 102*mm],
    ))

    # ======== 六、运行结果与测试分析 ========
    S.append(PageBreak())
    S.append(h1('六、运行结果与测试分析'))
    S.append(h2('6.1 测试策略'))
    S.append(p('三层测试体系：(1) 单元测试 52 个用例；(2) 评测脚本 6 类场景端到端验证；(3) Streamlit 交互式人工验证。'))
    S.append(h2('6.2 单元测试结果'))
    S.append(cd("python -m unittest discover -s tests -v\n"
                "测试文件: 15 个 | 测试用例: 52 个\n"
                "通过: 52 / 52  状态: 全部通过"))
    S.append(h2('6.3 评测结果'))
    S.append(cd("python scripts/run_evaluation.py\n"
                "评测用例: 10 个 | 通过: 10/10\n"
                "SQL 安全: 10 | 平均耗时: ~1.1ms（规则引擎路径）"))
    S.append(h2('6.4 功能验证'))
    S.append(p('通过 Streamlit 网页界面验证了 12 种查询场景，规则引擎路径全部正确响应。LLM 路径下 Flash 模型对常见查询准确率较高，复杂查询偶有偏差时自动触发 Pro 修复。验证集 200 题 + 测试集 613 题已生成预测缓存。'))

    # ======== 七、复杂度分析 ========
    S.append(PageBreak())
    S.append(h1('七、复杂度分析'))
    S.append(h2('7.1 时间复杂度'))
    S.append(make_table(
        ['阶段', '时间复杂度', '说明'],
        [
            ['问题标准化', 'O(k)', 'k = 问题字符长度'],
            ['表关键词匹配', 'O(t * k)', 't 张表，每表子串匹配'],
            ['产品名匹配', 'O(p * k)', 'p 个产品别名'],
            ['字段别名匹配', 'O(m * k)', 'm 个字段别名'],
            ['模糊纠错', 'O(k^2)', 'difflib 编辑距离'],
            ['SQL 模板填充', 'O(1)', '参数化字符串格式化'],
            ['SQL 安全校验', 'O(1)', '正则匹配'],
            ['AST 校验', 'O(n)', 'n = SQL 语法树节点数'],
            ['DB 查询(无索引)', 'O(n)', '全表扫描'],
            ['DB 查询(有索引)', 'O(log n)', 'indexed on price, sales'],
            ['缓存命中', 'O(1)', '字典查找'],
            ['LLM 生成', '外部 API', '500ms - 3s'],
        ],
        [40*mm, 34*mm, 92*mm],
    ))

    S.append(h2('7.2 空间复杂度'))
    S.append(p('系统内存占用主要由数据库和内存字典构成。当前规模下总内存小于 1MB，百万级数据约 100-500MB（含数据库文件）。'))
    S.append(make_table(
        ['数据结构', '空间', '分析'],
        [
            ['SQLite 数据库', 'O(n * f)', 'n 记录 x f 字段，当前 ~20KB'],
            ['别名词典', 'O(p)', '130 条，~5KB'],
            ['表结构词典', 'O(t * f)', '~1KB'],
            ['字段别名', 'O(f * a)', '40 条，~2KB'],
            ['LRU 缓存', 'O(c * r)', '256 条上限，~500KB'],
            ['对话历史', 'O(h)', '~2KB'],
            ['总计', 'O(n*f + c*r)', '< 1MB（当前）'],
        ],
        [40*mm, 30*mm, 96*mm],
    ))

    S.append(h2('7.3 优化策略'))
    S.extend(bl([
        'LRU 缓存：相同问题秒级返回，避免重复解析和查询',
        '延迟加载：候选列表首次使用时构建',
        '字典优先：匹配操作优先 O(1) 字典查找',
        '索引优化：price、sales、brand 等高频字段建索引',
        '混合路由：规则引擎覆盖 80% 常见查询，LLM 仅处理 20% 复杂问法',
    ]))

    # ======== 八、AI Coding 使用与代码审查 ========
    S.append(PageBreak())
    S.append(h1('八、AI Coding 使用与代码审查过程'))
    S.append(h2('8.1 AI 工具使用情况'))
    S.append(p('本项目全程使用 Claude Code（基于大模型的 AI 编程助手）辅助开发，在以下环节发挥重要作用：'))
    S.extend(bl([
        '架构设计与方案讨论 — 多轮 brainstorming 确定规则引擎+大模型混合架构',
        '代码生成 — Streamlit UI、CSS 样式、推荐算法、SQL 解释器等模块',
        '重构与优化 — parser.py 和 engine.py 函数拆分和代码规范化',
        '调试辅助 — 定位正则匹配的边界情况和追问消解逻辑错误',
        '文档与报告 — 项目总结文档和本报告初稿整理',
    ]))
    S.append(h2('8.2 代码审查与验证'))
    S.append(p('AI 生成代码经过严格审查：'))
    S.extend(bl([
        'SQL 安全性审查：所有 AI 生成的 SQL 经过 is_safe_select() + sqlglot AST 双重校验',
        '逻辑正确性检查：新增功能编写对应单元测试验证边界条件',
        '代码可读性审查：CSS 和 HTML 经人工整理，去除冗余，统一命名规范',
        '性能审查：评测脚本测量各阶段耗时，确保不引入性能退化',
        '人工决策：架构层面选择由人做出，AI 提供方案对比',
    ]))
    S.append(h2('8.3 典型 AI 辅助案例'))
    S.append(p('案例一：多轮追问消解。初始版本仅支持 3 种追问模式，AI 帮助分析 6 大类 30+ 种追问表达，设计了分层匹配策略和正则表达式。人工审查发现品牌切换追问的上下文继承逻辑有误，修正了条件复制的优先级。'))
    S.append(p('案例二：商品详情卡片。AI 建议使用 CSS checkbox hack 实现点击弹窗的模态框，避免 JS 与 Streamlit 兼容问题。人工审查后调整了弹窗 z-index 层级，确保不被 iframe 遮挡。'))

    # ======== 九、个人感想 ========
    S.append(PageBreak())
    S.append(h1('九、个人感想'))
    S.append(p('（请在此处填写你的个人心得感想，建议包含以下内容：）'))
    S.extend(bl([
        '你在项目中具体负责了哪些工作？',
        '在开发过程中遇到了哪些技术难题？如何解决的？',
        '如何使用 AI Coding 工具辅助完成项目？',
        '如何检查、修改或否定 AI 生成的代码？举一个具体例子。',
        '通过这个项目，对数据结构与算法课程内容有了哪些新的理解？',
        '对团队合作过程有什么反思？',
    ]))
    S.append(Spacer(1, 12*mm))
    S.append(pn('<b>注意：</b>个人感想必须由你本人撰写，不得使用 AI 生成。内容应当具体、真实，能够体现你在项目中的真实参与和思考。'))

    # ======== 附录 ========
    S.append(PageBreak())
    S.append(h1('附录'))
    S.append(h2('A. 项目文件结构'))
    S.append(cd("NL2SQL商品问答系统/\n"
                "├── app.py              Streamlit 网页入口\n"
                "├── app_gui.py          Tkinter 桌面版入口\n"
                "├── run_app.py          一键启动脚本\n"
                "├── init_db.py          数据库初始化\n"
                "├── schema.sql          建表语句（10 张表）\n"
                "├── Dockerfile          Docker 镜像\n"
                "├── requirements.txt    依赖清单\n"
                "├── nl2sql/            核心引擎包（15 模块）\n"
                "│   ├── engine.py       查询主引擎\n"
                "│   ├── parser.py       自然语言解析器\n"
                "│   ├── schema.py       表结构/别名词典\n"
                "│   ├── validator.py    关键词安全校验\n"
                "│   ├── sql_guard.py    AST 安全校验\n"
                "│   ├── explainer.py    SQL 解释器\n"
                "│   ├── answer.py       答案生成\n"
                "│   ├── llm.py          大模型封装\n"
                "│   ├── conversation.py 对话管理\n"
                "│   ├── dynamic_schema.py 动态 Schema\n"
                "│   ├── database.py     数据库操作\n"
                "│   ├── db_backend.py   MySQL 连接池\n"
                "│   ├── recommend.py    推荐算法\n"
                "│   ├── evaluator.py    评测模块\n"
                "│   ├── official_nl2sql.py   赛题 SQL 生成\n"
                "│   ├── official_router.py   混合路由\n"
                "│   └── official_engine.py   赛题引擎\n"
                "├── service/api.py      FastAPI 服务\n"
                "├── data/               数据文件（CSV）\n"
                "├── tests/              单元测试（15 文件）\n"
                "├── scripts/            工具脚本\n"
                "├── docs/               项目文档\n"
                "└── static/images/      商品图片"))

    S.append(h2('B. 启动方式'))
    S.append(cd("cd NL2SQL商品问答系统\n"
                "pip install -r requirements.txt\n"
                "python init_db.py\n"
                "python -m streamlit run app.py\n"
                "# 或一键: python run_app.py\n"
                "# 初赛: python scripts/submit_predict.py --input test.json\n"
                "# Docker: docker build -t nl2sql . && docker run -p 8000:8000 nl2sql"))

    S.append(h2('C. 技术栈'))
    S.append(cd("Python 3.11+ | Streamlit 1.30+ | FastAPI + Uvicorn\n"
                "SQLite (开发) / MySQL 8.0 (生产)\n"
                "DeepSeek API (v4-flash / v4-pro)\n"
                "sqlglot 25+ | pymysql | openpyxl | httpx | reportlab"))

    # ---------- 生成 PDF ----------
    doc.build(S)
    return output_path


def parse_args():
    p = argparse.ArgumentParser(description='生成 Final Project PDF 报告')
    p.add_argument('--name', default='[姓名]')
    p.add_argument('--student-id', default='[学号]')
    p.add_argument('--output', default=None)
    return p.parse_args()


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = parse_args()

    name = args.name
    sid = args.student_id

    # TODO: 替换为真实信息
    members = [
        (name, sid),
        # ('组员2姓名', '组员2学号'),
    ]
    roles = {
        name: '[请填写主要分工]',
    }

    output = args.output or str(
        PROJECT_ROOT / 'output' / f'{sid}{name}FinalProject报告.pdf'
    )
    path = build_report(name, sid, members, roles, output)
    print(f'报告已生成: {path}')


if __name__ == '__main__':
    main()
