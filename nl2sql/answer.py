from .parser import ParsedQuestion
from .recommend import SCENE_LABELS, explain_recommendation
from .schema import SCHEMA_MAP


def rows_to_answer(parsed: ParsedQuestion, rows: list[dict]) -> str:
    display_name = SCHEMA_MAP.get(parsed.table).display_name if parsed.table in SCHEMA_MAP else "商品"
    if not rows:
        return f"没有查询到符合条件的{display_name}。"

    if parsed.query_type == "count":
        return f"数据库中共有 {rows[0]['total_count']} 款{display_name}。"

    if parsed.query_type == "price":
        row = rows[0]
        return f"{row['model_name']} 的价格是 {row['price']} 元。"

    if parsed.query_type == "stock":
        row = rows[0]
        stock = row["stock"]
        status = "有库存" if stock > 0 else "暂时无货"
        return f"{row['model_name']} 当前{status}，库存数量为 {stock}。"

    if parsed.query_type in ("max", "min"):
        row = rows[0]
        label = "最贵" if parsed.query_type == "max" else "最便宜"
        return f"{label}的{display_name}是 {row['model_name']}，价格为 {row['price']} 元。"

    if parsed.query_type == "rank":
        names = "、".join(f"{row['model_name']}({row['sales']} 件)" for row in rows)
        return f"销量最高的{display_name}包括：{names}，共返回 {len(rows)} 条结果。"

    if parsed.query_type == "boolean_filter" and parsed.field == "noise_cancelling":
        names = "、".join(row["model_name"] for row in rows)
        return f"支持降噪的{display_name}有：{names}，共查询到 {len(rows)} 条结果。"

    if parsed.query_type == "filter":
        names = "、".join(row["model_name"] for row in rows)
        return f"符合条件的{display_name}有：{names}，共查询到 {len(rows)} 条结果。"

    if parsed.query_type == "brand_search":
        if parsed.series_filter:
            names = "、".join(
                f"{row['model_name']}（{row['price']} 元，库存 {row['stock']} 件）"
                for row in rows
            )
            return (
                f"为您找到 {parsed.value} 品牌 {parsed.series_filter} 系列商品 "
                f"{len(rows)} 款：{names}。"
            )
        names = "、".join(f"{row['category']}：{row['model_name']}({row['price']} 元，库存 {row['stock']})" for row in rows)
        return f"{parsed.value} 品牌相关商品有：{names}，共查询到 {len(rows)} 条结果。"

    if parsed.query_type == "recommend":
        names = "、".join(
            f"{row['model_name']}({row['price']} 元，续航 {row['battery_life']} 小时，库存 {row['stock']})"
            for row in rows
        )
        return f"根据预算和续航要求，推荐这些{display_name}：{names}。"

    if parsed.query_type == "semantic_recommend":
        if parsed.table == "earphone_info":
            names = "、".join(
                f"{row['model_name']}({row['price']} 元，续航 {row['battery_life']} 小时，库存 {row['stock']})"
                for row in rows
            )
        elif parsed.table == "phone_info":
            names = "、".join(
                f"{row['model_name']}({row['price']} 元，电池 {row['battery_capacity']}mAh，库存 {row['stock']})"
                for row in rows
            )
        elif parsed.table == "laptop_info":
            names = "、".join(
                f"{row['model_name']}({row['price']} 元，{row['cpu']}，{row['memory']}，库存 {row['stock']})"
                for row in rows
            )
        else:
            names = "、".join(str(row.get("model_name", row)) for row in rows)
        return f"DeepSeek 响应超时，我先根据问题里的预算、用途和商品属性做语义兜底推荐：{names}。"

    if parsed.query_type == "recent_sales_rank":
        row = rows[0]
        return (
            f"最近一个月销量最高的{display_name}是 {row['model_name']}，"
            f"销量为 {row['sales_volume']} 件，销售额为 {row['sales_amount']} 元。"
        )

    if parsed.query_type == "inventory_filter":
        names = "、".join(f"{row['model_name']}({row['stock']} 件)" for row in rows)
        return f"库存低于 {parsed.value} 件的{display_name}有：{names}，共查询到 {len(rows)} 条结果。"

    if parsed.query_type == "restock_list":
        names = "、".join(f"{row['model_name']}({row['stock']} 件，{row['warehouse']})" for row in rows)
        return f"当前需要补货的商品有：{names}，共 {len(rows)} 条。"

    if parsed.query_type == "brand_sales_sum":
        row = rows[0]
        return f"{row['brand']} 商品累计销量为 {row['total_sales']} 件，销售额为 {row['total_amount']} 元。"

    if parsed.query_type == "hot_low_stock":
        names = "、".join(f"{row['model_name']}(销量 {row['sales_volume']}，库存 {row['stock']})" for row in rows)
        return f"销量较高但库存不足的{display_name}有：{names}。"

    if parsed.query_type == "tag_recommend":
        names = "、".join(
            f"{row['model_name']}({row['price']} 元，评分 {row.get('rating') if row.get('rating') is not None else '暂无'}，库存 {row['stock']})"
            for row in rows
        )
        return f"根据\"{parsed.value}\"标签、价格和评价数据，推荐这些{display_name}：{names}。"

    if parsed.query_type == "promotion_recommend":
        names = "、".join(
            f"{row['model_name']}({row['discount_label']}，促销价 {row['promo_price']} 元，评分 {row.get('rating') if row.get('rating') is not None else '暂无'})"
            for row in rows
        )
        return f"当前评分较高且有促销的{display_name}包括：{names}。"

    if parsed.query_type == "spec_lookup":
        row = rows[0]
        labels = {
            "release_date": "上市时间",
            "color_options": "颜色",
            "weight": "重量",
            "screen_size": "屏幕尺寸",
            "warranty": "保修",
            "connectivity": "连接方式",
        }
        field = parsed.field or "weight"
        label = labels.get(field, field)
        return f"{row['model_name']} 的{label}是 {row[field]}。"

    if parsed.query_type == "scored_recommend":
        scene = "general"
        if isinstance(parsed.value, dict):
            scene = parsed.value.get("scene", "general")
        scene_label = SCENE_LABELS.get(scene, "通用推荐")

        lines = [f"根据「{scene_label}」场景为您综合排序，推荐以下 {len(rows)} 款{display_name}：\n"]
        for i, row in enumerate(rows, 1):
            price = row.get("price", "?")
            model = row.get("model_name", "?")
            reason = explain_recommendation(row, scene)
            score = row.get("_score_total", 0)
            lines.append(f"{i}. **{model}** — ¥{price} | 综合得分 {score:.0%} | {reason}")
        return "\n".join(lines)

    if parsed.query_type == "follow_up":
        conds = parsed.value if isinstance(parsed.value, list) else []
        cond_desc = " + ".join(
            f"{c['field']}{c['operator']}{c['value']}" for c in conds
        )
        names = "、".join(row["model_name"] for row in rows[:8])
        more = f"，等共 {len(rows)} 款" if len(rows) > 8 else f"，共 {len(rows)} 款"
        return f"缩窄范围（累计条件: {cond_desc}），为您筛选出以下{display_name}：{names}{more}。"

    if parsed.query_type == "multi_filter":
        conds = parsed.value if isinstance(parsed.value, list) else []
        cond_desc = "、".join(
            f"{c['field']}{c['operator']}{c['value']}" for c in conds
        )
        names = "、".join(row["model_name"] for row in rows[:8])
        more = f"，等共 {len(rows)} 款" if len(rows) > 8 else f"，共 {len(rows)} 款"
        return f"根据条件（{cond_desc}），为您筛选出以下{display_name}：{names}{more}。"

    return "当前问题类型暂不支持，请尝试价格、库存、筛选、统计、排序、销售报表或补货类问题。"
