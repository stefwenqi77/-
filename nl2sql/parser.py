from __future__ import annotations

import difflib
import re
from dataclasses import dataclass
from typing import Any

from .recommend import SCENE_KEYWORDS, detect_scene
from .schema import BRAND_KEYWORDS, FIELD_ALIASES, PRODUCT_ALIASES, SCHEMA_MAP, SERIES_KEYWORDS, TABLE_KEYWORDS

# ============================================================
# 模糊纠错: 用 difflib 查找最接近的匹配
# ============================================================

def fuzzy_correct_term(term: str, candidates: list[str], cutoff: float = 0.60) -> str | None:
    """对 term 在 candidates 中做模糊匹配, 返回最佳匹配(高于 cutoff 才生效)"""
    term_lower = term.lower().strip()
    # 先精确匹配
    for c in candidates:
        if c.lower() == term_lower:
            return c
    # 子串匹配 (如 "airpod" 包含于 "airpods pro 2")
    sub_matches = [c for c in candidates if term_lower in c.lower()]
    if len(sub_matches) == 1:
        return sub_matches[0]
    # 短词放宽阈值 (中文 1-2 字差异对短词影响大)
    actual_cutoff = cutoff
    if len(term) <= 3:
        actual_cutoff = max(0.35, cutoff - 0.25)
    # difflib 编辑距离匹配
    matches = difflib.get_close_matches(term, candidates, n=1, cutoff=actual_cutoff)
    return matches[0] if matches else None


def _build_product_candidates() -> list[str]:
    """收集所有已知产品名称作为模糊匹配候选"""
    candidates: list[str] = []
    for alias in PRODUCT_ALIASES:
        candidates.append(alias)
    # 加入所有 model_name
    seen = set()
    for table, canonical in PRODUCT_ALIASES.values():
        if canonical not in seen:
            seen.add(canonical)
            candidates.append(canonical)
    return candidates


def _build_brand_candidates() -> list[str]:
    """收集所有品牌名 + 别名作为模糊匹配候选"""
    candidates: list[str] = []
    for brand, aliases in BRAND_KEYWORDS.items():
        candidates.append(brand)
        candidates.extend(aliases)
    return candidates


_PRODUCT_CANDIDATES: list[str] | None = None
_BRAND_CANDIDATES: list[str] | None = None


def _get_product_candidates() -> list[str]:
    global _PRODUCT_CANDIDATES
    if _PRODUCT_CANDIDATES is None:
        _PRODUCT_CANDIDATES = _build_product_candidates()
    return _PRODUCT_CANDIDATES


def _get_brand_candidates() -> list[str]:
    global _BRAND_CANDIDATES
    if _BRAND_CANDIDATES is None:
        _BRAND_CANDIDATES = _build_brand_candidates()
    return _BRAND_CANDIDATES


# ============================================================
# 多条件组合过滤: 从一句话中提取多个 (field, operator, value)
# ============================================================

# 条件提取正则: 顺序很重要 — 具体字段在前, 避免被通用价格模式"抢匹配"
_COND_PATTERNS = [
    # 续航 (必须在 price 之前, 否则"大于7"会被 price>= 抢走)
    (r"续航\D*(?:大于|高于|超过)\s*(\d+(?:\.\d+)?)\s*(?:小时|h)", "battery_life", ">"),
    (r"续航\D*(?:低于|小于|少于|不足)\s*(\d+(?:\.\d+)?)\s*(?:小时|h)", "battery_life", "<"),
    (r"续航\D*(\d+(?:\.\d+)?)\s*(?:小时|h)", "battery_life", ">="),
    # 电池
    (r"(?:电池|电池容量)\D*(?:大于|高于|超过)\s*(\d+)\s*(?:m[aA][hH]|毫安)?", "battery_capacity", ">"),
    (r"(?:电池|电池容量)\D*(?:低于|小于|少于|不足)\s*(\d+)\s*(?:m[aA][hH]|毫安)?", "battery_capacity", "<"),
    (r"(?:电池|电池容量)\D*(\d+)\s*(?:m[aA][hH]|毫安)?", "battery_capacity", ">="),
    # 降噪 (布尔)
    (r"(?:有|支持|带|要)(?:主动)?降噪", "noise_cancelling", "="),
    (r"(?:没有|不需要|不要|无)(?:主动)?降噪", "noise_cancelling", "!="),
    # 存储
    (r"(\d+)\s*[gG][bB]?\s*(?:存储|内存|容量)?", "storage", "LIKE"),
    # 销量
    (r"销量\D*(\d+)", "sales", ">="),
    # 评分
    (r"评分\D*(\d+(?:\.\d+)?)", "rating", ">="),
    # 库存
    (r"库存\D*(?:低于|小于|少于|不足)\s*(\d+)", "stock", "<"),
    (r"库存\D*(?:大于|高于|超过|多于)\s*(\d+)", "stock", ">"),
    (r"库存\D*(\d+)", "stock", ">="),
    # 价格 — 放最后, 避免误匹配 (如"大于7小时"中的"大于7")
    (r"(?:价格|售价)?[在]?(\d+)(?:元|块)?(?:以内|以下|不到|不超过|低于|以下)", "price", "<="),
    (r"(?:价格|售价)?(?:低于|不到|不超过)(\d+)(?:元|块)?", "price", "<="),
    (r"(?:价格|售价)?(?:大于|高于|超过|不低于|至少)(\d+)(?:元|块)?", "price", ">="),
]

_BOOL_VALUES = {
    "是": "是",
    "否": "否",
    "有": "是",
    "没有": "否",
    "支持": "是",
    "不支持": "否",
}


def extract_multi_conditions(normalized: str, table: str) -> list[dict]:
    """从一句话中提取多个过滤条件, 返回 [{"field":..., "operator":..., "value":...}, ...]"""
    conditions: list[dict] = []
    matched_spans: list[tuple[int, int]] = []

    for pattern, field, default_op in _COND_PATTERNS:
        for m in re.finditer(pattern, normalized):
            start, end = m.start(), m.end()
            # 检查是否与已匹配区间重叠
            if any(s <= start < e or s < end <= e for s, e in matched_spans):
                continue
            matched_spans.append((start, end))

            if field == "noise_cancelling":
                # 布尔字段: value 从匹配文本推断
                raw = m.group(0)
                val = "否" if any(w in raw for w in ("没有", "不需要", "不要", "无")) else "是"
                conditions.append({"field": field, "operator": "=", "value": val})
            elif field == "storage":
                val = m.group(1)
                # 补全为常见格式: "256" → "256GB"
                conditions.append({"field": field, "operator": "LIKE", "value": f"%{val}GB%"})
            else:
                val = m.group(1) if m.lastindex and m.lastindex >= 1 else m.group(0)
                if field in {"battery_life", "rating"}:
                    val = float(val)
                elif field in {"battery_capacity", "sales", "stock", "price"}:
                    val = int(val)
                conditions.append({"field": field, "operator": default_op, "value": val})

    # 如果匹配到价格区间(如 "2000到4000元")则追加上限
    range_m = re.search(r"(\d+)\s*(?:到|至|-)\s*(\d+)\s*(?:元|块)", normalized)
    if range_m:
        lo, hi = int(range_m.group(1)), int(range_m.group(2))
        # 检查是否已被价格条件覆盖
        has_price = any(c["field"] == "price" for c in conditions)
        if not has_price:
            conditions.append({"field": "price", "operator": ">=", "value": lo})
        conditions.append({"field": "price", "operator": "<=", "value": hi})

    return conditions


@dataclass(frozen=True)
class ParsedQuestion:
    original: str
    normalized: str
    table: str
    query_type: str
    field: str | None = None
    operator: str | None = None
    value: Any | None = None
    product_name: str | None = None
    series_filter: str | None = None
    limit: int | None = None


def normalize_question(question: str) -> str:
    return re.sub(r"\s+", " ", question.strip().lower())


def match_product(normalized: str) -> tuple[str | None, str | None]:
    """精确匹配优先, 失败则模糊纠错"""
    # 按长度降序排列：优先匹配长别名（如"小米 14 pro"优于"小米 14"）
    sorted_aliases = sorted(PRODUCT_ALIASES.items(), key=lambda x: -len(x[0]))
    for alias, (table, canonical_name) in sorted_aliases:
        if alias in normalized:
            return table, canonical_name

    # ── 模糊纠错: 提取可能的商品名片段做匹配 ──
    words = re.findall(r"[一-鿿\w\-+.]+", normalized)
    for word in words:
        if len(word) < 3:
            continue
        corrected = fuzzy_correct_term(word, _get_product_candidates(), cutoff=0.62)
        if corrected:
            if corrected in PRODUCT_ALIASES:
                return PRODUCT_ALIASES[corrected]
            for alias, (tbl, canonical) in PRODUCT_ALIASES.items():
                if canonical == corrected:
                    return tbl, canonical

    return None, None


def match_table(normalized: str) -> str:
    product_table, _ = match_product(normalized)
    if product_table:
        return product_table

    for table, keywords in TABLE_KEYWORDS.items():
        if any(keyword in normalized for keyword in keywords):
            return table
    return "phone_info"


def match_brand(normalized: str) -> str | None:
    """精确匹配优先, 失败则模糊纠错"""
    for brand, aliases in BRAND_KEYWORDS.items():
        if any(alias.lower() in normalized for alias in aliases):
            return brand

    # ── 模糊纠错 ──
    words = re.findall(r"[一-鿿\w\-+.]+", normalized)
    for word in words:
        if len(word) < 2:
            continue
        corrected = fuzzy_correct_term(word, _get_brand_candidates(), cutoff=0.65)
        if corrected:
            for brand, aliases in BRAND_KEYWORDS.items():
                if corrected == brand or corrected in aliases:
                    return brand

    return None


def match_series(normalized: str) -> str | None:
    for series_name, aliases in SERIES_KEYWORDS.items():
        if any(alias in normalized for alias in aliases):
            return series_name
    return None


def match_field(normalized: str, table: str) -> str:
    if "重量" in normalized or "多重" in normalized:
        return "weight"
    if "屏幕" in normalized or "尺寸" in normalized:
        return "screen_size"
    if "保修" in normalized or "质保" in normalized:
        return "warranty"
    if "连接" in normalized or "蓝牙" in normalized or "wifi" in normalized or "wi-fi" in normalized:
        return "connectivity"
    if "颜色" in normalized or "配色" in normalized:
        return "color_options"
    if "上市" in normalized or "发布时间" in normalized or "发布" in normalized:
        return "release_date"
    if "降噪" in normalized:
        return "noise_cancelling"
    if "续航" in normalized and table == "earphone_info":
        return "battery_life"
    if "电池" in normalized or "mah" in normalized:
        return "battery_capacity"
    if "销量" in normalized or "销售额" in normalized or "卖得最好" in normalized:
        return "sales"
    if "库存" in normalized or "有货" in normalized or "还有" in normalized or "补货" in normalized:
        return "stock"
    if "价格" in normalized or "多少钱" in normalized or "售价" in normalized:
        return "price"

    for field, aliases in FIELD_ALIASES.items():
        if any(alias in normalized for alias in aliases):
            return field
    return "price"


def extract_comparison(normalized: str) -> tuple[str | None, int | float | None]:
    match = re.search(r"(大于|高于|超过|低于|小于|少于|不超过|不高于)\s*(\d+(?:\.\d+)?)", normalized)
    if not match:
        return None, None

    word, raw_value = match.groups()
    value = float(raw_value) if "." in raw_value else int(raw_value)
    if word in ("大于", "高于", "超过"):
        return ">", value
    if word in ("不超过", "不高于"):
        return "<=", value
    return "<", value


def resolve_references(
    question: str, context: object | None
) -> str:
    """Resolve pronouns, implicit subjects, and contextual follow-up references."""
    if context is None or not getattr(context, "last_turn", None):
        return question

    last = context.last_turn
    q = question.strip()

    category_cn = {
        "phone_info": "手机",
        "laptop_info": "笔记本",
        "earphone_info": "耳机",
        "all_products": "商品",
    }.get(last.table, "商品")

    # ── 1. Pronoun → product name ──────────────────────────────
    pronoun_map = {
        "它": last.product_name,
        "这个": last.product_name,
        "这款": last.product_name,
        "那个": last.product_name,
        "那款": last.product_name,
    }
    for pronoun, product in pronoun_map.items():
        if product and pronoun in q:
            q = q.replace(pronoun, product)
            break

    # ── 2. Implicit subject + field inquiry ────────────────────
    # "价格呢？" / "多少钱？" → inherit product from last turn
    if last.product_name:
        implicit_patterns: list[tuple[str, str]] = [
            (r"^(价格|价钱|多少钱|什么价格|什么价|售价)[？?]?$",
             f"{last.product_name} 的价格是多少？"),
            (r"^(库存|还有货吗|有货吗|有没有货|还有货|还有库存吗)[？?]?$",
             f"{last.product_name} 还有库存吗？"),
            (r"^(重量|多重|重量多少|多重了)[？?]?$",
             f"{last.product_name} 的重量是多少？"),
            (r"^(电池|电池容量|电池多大|电池多少)[？?]?$",
             f"{last.product_name} 的电池容量是多少？"),
            (r"^(续航|续航多久|续航怎么样|续航如何|电池续航)[？?]?$",
             f"{last.product_name} 的续航怎么样？"),
            (r"^(销量|卖得怎么样|卖得好吗|卖得如何|销量怎么样|销量如何)[？?]?$",
             f"{last.product_name} 的销量怎么样？"),
            (r"^(评价|口碑|评分|评价怎么样|口碑怎么样|好不好|评价如何)[？?]?$",
             f"{last.product_name} 的评价怎么样？"),
            (r"^(屏幕|屏幕多大|屏幕尺寸|屏幕怎么样)[？?]?$",
             f"{last.product_name} 的屏幕多大？"),
            (r"^(保修|质保|保修多久|保修期|质保多久)[？?]?$",
             f"{last.product_name} 保修多久？"),
            (r"^(颜色|配色|有哪些颜色|有什么颜色|什么颜色|颜色有哪些)[？?]?$",
             f"{last.product_name} 有哪些颜色？"),
            (r"^(配置|参数|规格|配置怎么样|配置如何|参数怎么样)[？?]?$",
             f"{last.product_name} 的配置怎么样？"),
        ]
        for pattern, replacement in implicit_patterns:
            if re.match(pattern, q):
                return replacement

    # ── 3. "XX呢？" generic field inquiry ──────────────────────
    if last.product_name:
        field_redirects = {
            "价格": f"{last.product_name} 的价格是多少？",
            "价钱": f"{last.product_name} 的价格是多少？",
            "库存": f"{last.product_name} 还有库存吗？",
            "重量": f"{last.product_name} 的重量是多少？",
            "电池": f"{last.product_name} 的电池容量是多少？",
            "续航": f"{last.product_name} 的续航怎么样？",
            "销量": f"{last.product_name} 的销量怎么样？",
            "评价": f"{last.product_name} 的评价怎么样？",
            "评分": f"{last.product_name} 的评价怎么样？",
            "口碑": f"{last.product_name} 的评价怎么样？",
            "屏幕": f"{last.product_name} 的屏幕多大？",
            "保修": f"{last.product_name} 保修多久？",
            "颜色": f"{last.product_name} 有哪些颜色？",
            "配置": f"{last.product_name} 的配置怎么样？",
            "参数": f"{last.product_name} 的配置怎么样？",
        }
        m = re.match(r"^(.+?)呢[？?]?$", q)
        if m and m.group(1) in field_redirects:
            return field_redirects[m.group(1)]

    # ── 4. Brand / category follow-up ──────────────────────────
    brand_patterns = [
        r"^那?(.+?)的呢[？?]?$",
        r"^那?(.+?)有吗[？?]?$",
        r"^那?(.+?)有没有[？?]?$",
        r"^那?(.+?)怎么样[？?]?$",
        r"^那(.+?)呢[？?]?$",
    ]
    for pattern in brand_patterns:
        m = re.match(pattern, q)
        if not m or not last.table:
            continue
        brand_or_name = m.group(1).strip()
        if brand_or_name in ("手机", "笔记本", "耳机", "电脑", "平板"):
            continue
        from .schema import BRAND_KEYWORDS  # noqa: E402

        is_known_brand = any(
            brand_or_name in aliases or brand_or_name == brand
            for brand, aliases in BRAND_KEYWORDS.items()
        )
        if is_known_brand and last.query_type in ("price", "stock") and last.field:
            return f"{brand_or_name}{category_cn}的{last.field}怎么样？"
        return f"{brand_or_name}{category_cn}有哪些？"

    # ── 5. "还有别的吗？" → expand recommendations ─────────────
    if re.match(
        r"^(还有别的吗|还有其他的吗|还有吗|再看看其他的|再看看别的|再推荐几个|还有别的推荐吗)[？?]?$",
        q,
    ):
        return f"除了之前的，还有哪些{category_cn}推荐？"

    # ── 6. Refinement: cheaper / better / more expensive ───────
    if last.product_name:
        if re.match(r"^(有没有|有)(更)?便宜(一点|些|点)的[？?]?$", q):
            return f"比{last.product_name}便宜的{category_cn}有哪些？"
        if re.match(r"^(有没有|有)(更)?贵(一点|些|点)的[？?]?$", q):
            return f"比{last.product_name}贵的{category_cn}有哪些？"
        if re.match(r"^(有没有|有)(更)?好(一点|些|点)的[？?]?$", q):
            return f"比{last.product_name}销量更高的{category_cn}有哪些？"
        compare_m = re.match(r"^和(.+?)比(呢|哪个好|怎么样)[？?]?$", q)
        if compare_m:
            return f"{last.product_name} 和 {compare_m.group(1)} 哪个更好？"

    return q


def _infer_table_from_conditions(conds: list[dict], fallback: str) -> str:
    """根据条件字段推断应查询哪张表"""
    earphone_fields = {"noise_cancelling", "battery_life"}
    phone_fields = {"battery_capacity", "storage", "chip"}
    laptop_fields = {"cpu", "memory"}
    for c in conds:
        f = c["field"]
        if f in earphone_fields:
            return "earphone_info"
        if f in phone_fields:
            return "phone_info"
        if f in laptop_fields:
            return "laptop_info"
    return fallback


def _detect_narrowing(normalized: str, context: object | None, current_table: str) -> tuple[list[dict] | None, str]:
    """检测是否为缩窄追问。返回 (合并条件列表, 表名) 或 (None, current_table)。"""
    if context is None or not getattr(context, "last_turn", None):
        return None, current_table
    last = context.last_turn
    if not getattr(last, "is_narrowable", False):
        return None, current_table

    # 追问时继承上一轮的表
    table = last.table

    # 新的追问必须能提取到条件 (先用原始 table 提取)
    new_conds = extract_multi_conditions(normalized, table)
    if not new_conds:
        # 额外处理: "要有降噪的" / "带降噪的" 等没有数字的布尔追问
        if re.search(r"(?:要|想要|只要|就要)(?:有|带|支持)?(?:主动)?降噪", normalized):
            new_conds = [{"field": "noise_cancelling", "operator": "=", "value": "是"}]
        elif re.search(r"(?:不要|去掉|排除)(?:主动)?降噪", normalized):
            new_conds = [{"field": "noise_cancelling", "operator": "!=", "value": "是"}]
        else:
            return None, current_table

    # 合并条件: 旧条件 + 新条件
    old_conds = last.active_conditions or []
    merged = list(old_conds)  # 拷贝旧条件
    for nc in new_conds:
        # 如果同字段的条件已存在, 替换之 (如"价格3000以内"后再"价格2000以内")
        replaced = False
        for i, oc in enumerate(merged):
            if oc["field"] == nc["field"]:
                merged[i] = nc
                replaced = True
                break
        if not replaced:
            merged.append(nc)

    # 若上一轮是跨品类查询(all_products), 根据新条件推断具体表
    if table == "all_products":
        table = _infer_table_from_conditions(merged, current_table)

    return merged, table


def parse_question(
    question: str, context: object | None = None
) -> ParsedQuestion:
    resolved = resolve_references(question, context)
    normalized = normalize_question(resolved)
    product_table, product_name = match_product(normalized)
    table = product_table or match_table(normalized)
    field = match_field(normalized, table)

    # ── 追问检测: 上一轮可缩窄 + 本轮是短条件 → follow_up ──
    follow_up_conds, follow_up_table = _detect_narrowing(normalized, context, table)
    if follow_up_conds is not None:
        return ParsedQuestion(
            question, normalized, follow_up_table, "follow_up",
            field="multi", operator="narrow",
            value=follow_up_conds,
            limit=10,
        )

    # ── 多条件组合过滤: 检测是否有 2+ 筛选条件 ─────────────────
    multi_conds = extract_multi_conditions(normalized, table)
    if len(multi_conds) >= 2:
        return ParsedQuestion(
            question, normalized, table, "multi_filter",
            field="multi", operator="and",
            value=multi_conds,
            limit=10,
        )

    # ── 单条件(价格/电池/续航/存储) ──
    if len(multi_conds) == 1:
        cond = multi_conds[0]
        if cond["field"] == "stock" and ("库存" in normalized or "剩余" in normalized):
            return ParsedQuestion(
                question, normalized, table, "inventory_filter",
                field="stock", operator=cond["operator"],
                value=cond["value"],
            )
        if cond["field"] in ("price", "battery_capacity", "battery_life", "storage", "stock", "sales", "rating"):
            if cond["operator"] == "LIKE":
                return ParsedQuestion(
                    question, normalized, table, "filter",
                    field=cond["field"], operator="LIKE",
                    value=cond["value"],
                )
            else:
                return ParsedQuestion(
                    question, normalized, table, "filter",
                    field=cond["field"], operator=cond["operator"],
                    value=cond["value"],
                )

    if "销量高" in normalized and ("库存不足" in normalized or "库存低" in normalized):
        return ParsedQuestion(question, normalized, table, "hot_low_stock", field="sales", value=500, limit=5)

    if ("最近" in normalized or "本月" in normalized or "最近一个月" in normalized) and "销量最高" in normalized:
        return ParsedQuestion(question, normalized, table, "recent_sales_rank", field="sales", limit=1)

    if "需要补货" in normalized or "补货" in normalized:
        return ParsedQuestion(question, normalized, table, "restock_list", field="stock")

    brand = match_brand(normalized)
    if brand and ("总销量" in normalized or "总销售" in normalized or "累计销量" in normalized):
        return ParsedQuestion(question, normalized, table, "brand_sales_sum", field="sales", value=brand)

    if brand and not product_name:
        series = match_series(normalized)
        return ParsedQuestion(
            question, normalized,
            "all_products", "brand_search",
            field="brand", value=brand,
            series_filter=series,
        )

    # ── Comparison queries ──────────────────────────────────────
    compare_m = re.match(r"比(.+?)(便宜|更便宜|贵|更贵|评分更高|更好)的(.+?)有哪些[？?]?$", normalized)
    if compare_m:
        ref_product = compare_m.group(1).strip()
        comp_word = compare_m.group(2)
        if comp_word in ("便宜", "更便宜"):
            comp_field, comp_dir = "price", "<"
        elif comp_word in ("贵", "更贵"):
            comp_field, comp_dir = "price", ">"
        else:
            comp_field, comp_dir = "sales", ">"
        return ParsedQuestion(
            question, normalized, table, "compare",
            field=comp_field, operator=comp_dir,
            value={"reference_product": ref_product, "field": comp_field, "direction": comp_dir},
            product_name=product_name, limit=5,
        )

    cross_m = re.match(r"(.+?)和(.+?)哪个(更好|更值得买|性价比高|更划算|好)[？?]?$", normalized)
    if cross_m:
        product_a = cross_m.group(1).strip()
        product_b = cross_m.group(2).strip()
        return ParsedQuestion(
            question, normalized, table, "cross_compare",
            value={"product_a": product_a, "product_b": product_b},
            limit=2,
        )

    operator, value = extract_comparison(normalized)
    if field in {"weight", "screen_size", "warranty", "connectivity", "color_options", "release_date"}:
        return ParsedQuestion(question, normalized, table, "spec_lookup", field=field, product_name=product_name)

    wants_promotion = any(word in normalized for word in ("促销", "优惠", "降价", "折扣", "补贴"))
    wants_rating = any(word in normalized for word in ("评分", "评价", "口碑", "好评"))
    if wants_promotion and wants_rating:
        return ParsedQuestion(question, normalized, table, "promotion_recommend", field="rating", value=4.5, limit=5)

    # ── 原有推荐逻辑 ─────────────────────────────────────────────
    wants_recommendation = any(word in normalized for word in ("推荐", "适合", "帮我看看", "帮我找", "有什么", "怎么选"))
    budget_sensitive = any(word in normalized for word in ("预算不高", "预算有限", "不太贵", "便宜", "性价比"))
    wants_long_battery = any(word in normalized for word in ("续航好", "续航长", "续航久", "续航好一点"))

    if table == "earphone_info" and wants_recommendation and (budget_sensitive or wants_long_battery):
        return ParsedQuestion(
            question,
            normalized,
            table,
            "recommend",
            field="battery_life",
            operator="recommend",
            value={"max_price": 1000 if budget_sensitive else None, "min_battery_life": 7 if wants_long_battery else None},
            limit=5,
        )

    # ── 场景推荐（多维评分引擎）─────────────────────────────────
    if wants_recommendation and not product_name:
        scene = detect_scene(normalized)
        if scene != "general":
            return ParsedQuestion(
                question, normalized, table, "scored_recommend",
                field="scene", operator="scored",
                value={"scene": scene},
                limit=5,
            )

    if any(word in normalized for word in ("学生党", "适合学生")) and any(
        word in normalized for word in ("怎么选", "推荐", "适合", "买", "看看")
    ):
        return ParsedQuestion(question, normalized, table, "tag_recommend", field="tag", value="学生党", limit=5)

    if field == "stock" and operator and ("库存" in normalized or "剩余" in normalized):
        return ParsedQuestion(question, normalized, table, "inventory_filter", field="stock", operator=operator, value=value)

    if "多少款" in normalized or "一共" in normalized or "数量" in normalized:
        return ParsedQuestion(question, normalized, table, "count")

    if "最贵" in normalized or "最高价格" in normalized:
        return ParsedQuestion(question, normalized, table, "max", field="price")

    if "最便宜" in normalized or "最低价格" in normalized:
        return ParsedQuestion(question, normalized, table, "min", field="price")

    if "销量最高" in normalized or "销量最好" in normalized or "卖得最好" in normalized:
        return ParsedQuestion(question, normalized, table, "rank", field="sales", limit=5)

    if field == "noise_cancelling":
        return ParsedQuestion(question, normalized, table, "boolean_filter", field=field, operator="=", value="是")

    if operator and field in SCHEMA_MAP[table].fields:
        return ParsedQuestion(question, normalized, table, "filter", field=field, operator=operator, value=value)

    if field == "stock":
        return ParsedQuestion(question, normalized, table, "stock", field=field, product_name=product_name)

    if field == "price":
        return ParsedQuestion(question, normalized, table, "price", field=field, product_name=product_name)

    return ParsedQuestion(question, normalized, table, "unsupported", field=field, product_name=product_name)
