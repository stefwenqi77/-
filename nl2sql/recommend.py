"""多维推荐排序引擎 — 场景感知 + 加权评分 + 归一化排序."""

from __future__ import annotations

import math
from typing import Any


# ── 场景权重矩阵 ──────────────────────────────────────────────

SCENE_PROFILES: dict[str, dict[str, float]] = {
    "student": {
        "price": 0.50, "performance": 0.20, "battery": 0.10,
        "rating": 0.10, "sales": 0.05, "stock": 0.05,
    },
    "business": {
        "price": 0.10, "performance": 0.25, "battery": 0.30,
        "rating": 0.20, "sales": 0.10, "stock": 0.05,
    },
    "gaming": {
        "price": 0.15, "performance": 0.45, "battery": 0.10,
        "rating": 0.15, "sales": 0.10, "stock": 0.05,
    },
    "photography": {
        "price": 0.15, "performance": 0.40, "battery": 0.15,
        "rating": 0.20, "sales": 0.05, "stock": 0.05,
    },
    "commute": {
        "price": 0.40, "performance": 0.05, "battery": 0.30,
        "rating": 0.15, "sales": 0.05, "stock": 0.05,
    },
    "general": {
        "price": 0.35, "performance": 0.15, "battery": 0.15,
        "rating": 0.20, "sales": 0.10, "stock": 0.05,
    },
}

SCENE_LABELS: dict[str, str] = {
    "student": "学生党",
    "business": "商务办公",
    "gaming": "游戏娱乐",
    "photography": "摄影拍照",
    "commute": "通勤日用",
    "general": "通用推荐",
}

SCENE_EMOJI: dict[str, str] = {
    "student": "🎓",
    "business": "💼",
    "gaming": "🎮",
    "photography": "📷",
    "commute": "🚇",
    "general": "🎯",
}

SCENE_DESC: dict[str, str] = {
    "student": "优先考虑价格与性价比，兼顾学习和日常使用",
    "business": "优先考虑续航与便携，适合出差和办公场景",
    "gaming": "优先考虑性能与散热，满足高负载游戏需求",
    "photography": "优先考虑拍照与影像能力，记录精彩瞬间",
    "commute": "优先考虑价格与续航，满足日常通勤需求",
    "general": "综合价格、口碑、性能等多维度均衡排序",
}

WEIGHT_LABELS: dict[str, str] = {
    "price": "价格",
    "performance": "性能",
    "battery": "续航",
    "rating": "评分",
    "sales": "销量",
    "stock": "库存",
}

SCENE_KEYWORDS: dict[str, list[str]] = {
    "student":      ["学生", "上学", "上课", "考研", "宿舍", "学生党", "适合学生"],
    "business":     ["办公", "商务", "出差", "会议", "工作", "轻薄", "便携", "轻薄本"],
    "gaming":       ["游戏", "打游戏", "电竞", "帧率", "显卡", "吃鸡", "原神", "3a"],
    "photography":  ["拍照", "摄影", "相机", "vlog", "自拍", "录像", "影像"],
    "commute":      ["通勤", "地铁", "公交", "日常", "上下班", "出门"],
}


def detect_scene(question: str) -> str:
    """从问题文本识别用户场景，返回 scene key，默认 'general'."""
    normalized = question.lower()
    for scene, keywords in SCENE_KEYWORDS.items():
        if any(kw in normalized for kw in keywords):
            return scene
    return "general"


# ── 性能分映射 ─────────────────────────────────────────────────

# 手机芯片性能阶梯（综合 Geekbench / 安兔兔 / 天梯图近似）
CHIP_TIER: dict[str, float] = {
    "a17 pro":   1.00, "a16 bionic": 0.88, "a15 bionic": 0.75,
    "snapdragon 8 gen 3": 0.98, "snapdragon 8 gen 2": 0.85, "snapdragon 8+ gen 1": 0.78,
    "snapdragon 8 gen 1": 0.70, "snapdragon 7+ gen 2": 0.62, "snapdragon 7 gen 1": 0.50,
    "snapdragon 6 gen 1": 0.40,
    "dimensity 9300": 0.95, "dimensity 9200": 0.82, "dimensity 9000": 0.72,
    "dimensity 8300": 0.65, "dimensity 8200": 0.55, "dimensity 7200": 0.45,
    "dimensity 7050": 0.38, "dimensity 6100+": 0.30, "dimensity 6020": 0.25,
    "kirin 9000s": 0.80, "kirin 9000": 0.72,
    "tensor g3": 0.70, "tensor g2": 0.60,
    "exynos 2400": 0.78, "exynos 2200": 0.65,
    "exynos 1380": 0.42, "exynos 1330": 0.30,
}

# 笔记本 CPU 性能阶梯（综合 PassMark / Geekbench 近似）
CPU_TIER: dict[str, float] = {
    "m3": 0.78, "m3 pro": 0.88, "m3 max": 0.98,
    "m2": 0.68, "m2 pro": 0.78, "m2 max": 0.90,
    "m1": 0.55, "m1 pro": 0.65, "m1 max": 0.75,
    "core ultra 9": 0.95, "core ultra 7": 0.85, "core ultra 5": 0.72,
    "core i9-13900h": 0.92, "core i7-13700h": 0.80, "core i5-13500h": 0.65,
    "core i7-1360p": 0.62, "core i5-1340p": 0.50,
    "core i7-1260p": 0.52, "core i5-1240p": 0.42,
    "ryzen 9 7940hs": 0.93, "ryzen 7 7840hs": 0.82, "ryzen 5 7640hs": 0.65,
    "ryzen 7 7840u": 0.70, "ryzen 5 7640u": 0.55,
    "ryzen 7 7730u": 0.58, "ryzen 5 7530u": 0.45,
    "ryzen 7 6800h": 0.68, "ryzen 5 6600h": 0.52,
    "ryzen 7 5825u": 0.48, "ryzen 5 5625u": 0.38,
}


def _chip_score(chip: str) -> float:
    """根据芯片名称返回 0-1 性能分，未知芯片按中档处理."""
    if not chip:
        return 0.40
    chip_lower = chip.lower().strip()
    for key, score in CHIP_TIER.items():
        if key in chip_lower:
            return score
    return 0.40


def _cpu_score(cpu: str) -> float:
    """根据 CPU 名称返回 0-1 性能分."""
    if not cpu:
        return 0.40
    cpu_lower = cpu.lower().strip()
    # 精确匹配优先
    for key, score in CPU_TIER.items():
        if key == cpu_lower:
            return score
    # 模糊匹配
    for key, score in CPU_TIER.items():
        if key in cpu_lower:
            return score
    return 0.40


def _earphone_perf_score(row: dict) -> float:
    """耳机性能分：降噪能力 + 价格档位综合."""
    score = 0.30
    nc = str(row.get("noise_cancelling", "")).strip()
    if nc == "是":
        score += 0.35
    price = float(row.get("price", 0))
    if price >= 1500:
        score += 0.35
    elif price >= 800:
        score += 0.25
    elif price >= 400:
        score += 0.15
    else:
        score += 0.05
    return min(score, 1.0)


# ── 归一化 ─────────────────────────────────────────────────────

def _min_max_norm(value: float, min_val: float, max_val: float) -> float:
    """Min-max 归一化到 0-1，边界情况返回 0.5."""
    if max_val <= min_val:
        return 0.5
    return max(0.0, min(1.0, (value - min_val) / (max_val - min_val)))


def _invert_norm(value: float, min_val: float, max_val: float) -> float:
    """反向归一化（值越低分数越高，用于价格）."""
    return 1.0 - _min_max_norm(value, min_val, max_val)


def normalize_scores(rows: list[dict], table: str) -> list[dict]:
    """为每行添加 _score_* 归一化字段，原地修改并返回."""
    if not rows:
        return rows

    prices   = [r.get("price", 0) or 0 for r in rows]
    ratings  = [r.get("rating", 0) or 0 for r in rows]
    sales    = [r.get("sales", 0) or r.get("sales_volume", 0) or 0 for r in rows]
    stocks   = [r.get("stock", 0) or 0 for r in rows]

    p_min, p_max = min(prices), max(prices)
    r_min, r_max = min(ratings), max(ratings)
    s_min, s_max = min(sales), max(sales)

    if table == "phone_info":
        battery_vals = [r.get("battery_capacity", 0) or 0 for r in rows]
    elif table == "laptop_info":
        battery_vals = [4000] * len(rows)  # 笔记本无电池字段，按中等偏上估算
    else:
        battery_vals = [r.get("battery_life", 0) or 0 for r in rows]
    b_min, b_max = min(battery_vals), max(battery_vals)

    log_max_sales = math.log(max(sales) + 1) if max(sales) > 0 else 1.0

    for i, row in enumerate(rows):
        price = prices[i]
        row["_score_price"] = _invert_norm(price, p_min, p_max)

        if table == "phone_info":
            bat = battery_vals[i]
            row["_score_battery"] = _min_max_norm(bat, b_min, b_max)
            row["_score_perf"] = _chip_score(row.get("chip", ""))
        elif table == "laptop_info":
            row["_score_battery"] = 0.55  # 默认中档续航
            row["_score_perf"] = _cpu_score(row.get("cpu", ""))
        else:
            bat = battery_vals[i]
            row["_score_battery"] = _min_max_norm(bat, b_min, b_max)
            row["_score_perf"] = _earphone_perf_score(row)

        rating = ratings[i]
        row["_score_rating"] = (rating - 1) / 4 if r_max > r_min else 0.5

        sale = sales[i]
        row["_score_sales"] = math.log(sale + 1) / log_max_sales if log_max_sales > 0 else 0.0

        stock = stocks[i]
        row["_score_stock"] = min(stock / 50.0, 1.0)

    return rows


# ── 评分与排序 ─────────────────────────────────────────────────

def rank_products(rows: list[dict], scene: str = "general", top_n: int = 5) -> list[dict]:
    """按场景权重计算综合分并降序排列，返回 TOP N."""
    if not rows:
        return rows

    weights = SCENE_PROFILES.get(scene, SCENE_PROFILES["general"])
    for row in rows:
        total = 0.0
        for dim, w in weights.items():
            total += row.get(f"_score_{dim}", 0.0) * w
        row["_score_total"] = round(total, 4)
        row["_scene"] = scene

    rows.sort(key=lambda r: r.get("_score_total", 0), reverse=True)
    return rows[:top_n]


def explain_recommendation(row: dict, scene: str) -> str:
    """为单个商品生成简短推荐理由，基于得分最高的 2 个维度."""
    dims = [
        ("price",       "价格亲民"),
        ("performance", "性能出色"),
        ("battery",     "续航持久"),
        ("rating",      "用户口碑好"),
        ("sales",       "热销爆款"),
        ("stock",       "库存充足"),
    ]
    contributions = []
    for key, label in dims:
        score = row.get(f"_score_{key}", 0)
        contributions.append((score, label))
    contributions.sort(reverse=True)
    top_reasons = [label for _, label in contributions[:2]]
    return "、".join(top_reasons)


# ── 一键评分入口 ───────────────────────────────────────────────

def score_and_rank(
    rows: list[dict],
    question: str,
    table: str,
    top_n: int = 5,
) -> tuple[list[dict], str]:
    """一站式评分排序：检测场景 → 归一化 → 加权排序 → 返回结果.

    Returns:
        (scored_rows, scene): 排序后的商品列表和检测到的场景 key
    """
    scene = detect_scene(question)
    normalize_scores(rows, table)
    ranked = rank_products(rows, scene, top_n)
    return ranked, scene
