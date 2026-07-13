"""
商品图片批量下载脚本 — 百度图片搜索版
使用方法：
  1. pip install requests beautifulsoup4
  2. python scripts/download_images.py          # 仅下载缺失的图片
  3. python scripts/download_images.py --force   # 强制重新下载所有图片（覆盖旧的）

搜索源（按优先级）：
  1. 百度图片搜索（image.baidu.com）— 中国区最稳定
  2. Bing 图片搜索（备用）
"""
import csv
import os
import re
import json
import time
import requests
from pathlib import Path
from urllib.parse import quote

CSV_PATH = Path("data/product_specs.csv")
OUTPUT_DIR = Path("static/images")
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"


def safe_filename(text: str) -> str:
    text = text.replace(" ", "_").replace("/", "_").replace("+", "plus")
    return re.sub(r'[<>:"/\\|?*]', "", text)


def download_img(url: str, filepath: Path) -> bool:
    """下载图片，支持防盗链"""
    try:
        headers = {
            "User-Agent": USER_AGENT,
            "Referer": "https://image.baidu.com/",
        }
        r = requests.get(url, headers=headers, timeout=15)
        if r.status_code == 200 and len(r.content) > 2000:
            filepath.parent.mkdir(parents=True, exist_ok=True)
            filepath.write_bytes(r.content)
            return True
    except Exception:
        pass
    return False


def search_baidu_images(query: str, retries: int = 2) -> str | None:
    """
    百度图片搜索。
    通过解析搜索结果页中的 JSON 数据获取图片直链。
    优先选大尺寸图片（更可能是官方宣传图）。
    """
    search_url = "https://image.baidu.com/search/acjson"
    params = {
        "tn": "resultjson_com",
        "logid": "",
        "ipn": "rj",
        "ct": "201326592",
        "is": "",
        "fp": "result",
        "queryWord": query,
        "cl": "2",
        "lm": "-1",
        "ie": "utf-8",
        "oe": "utf-8",
        "adpicid": "",
        "st": "-1",
        "z": "",
        "ic": "0",
        "hd": "",
        "latest": "",
        "copyright": "",
        "word": query,
        "s": "",
        "se": "",
        "tab": "",
        "width": "",
        "height": "",
        "face": "0",
        "istype": "2",
        "qc": "",
        "nc": "1",
        "fr": "",
        "expermode": "",
        "force": "",
        "pn": "0",
        "rn": "20",  # 取前20张，从中挑最好的
        "gsm": "1e",
    }
    headers = {
        "User-Agent": USER_AGENT,
        "Referer": "https://image.baidu.com/",
        "Accept": "application/json, text/plain, */*",
    }

    for attempt in range(retries):
        try:
            r = requests.get(search_url, params=params, headers=headers, timeout=15)
            if r.status_code != 200:
                continue
            text = r.text.lstrip("﻿")
            data = json.loads(text)
            items = data.get("data", [])

            # 筛选：尺寸>300px 的图片（排除小图标和头像）
            candidates = []
            for item in items:
                img_url = item.get("thumbURL") or item.get("middleURL") or item.get("hoverURL")
                if not img_url:
                    continue
                w = item.get("width", 0) or 0
                h = item.get("height", 0) or 0
                try:
                    w, h = int(w), int(h)
                except (ValueError, TypeError):
                    w, h = 0, 0
                # 过滤掉太小的图（<300px）
                if w < 300 and h < 300:
                    continue
                # 计算总分：尺寸越大分越高（倾向大图）
                score = w * h
                candidates.append((score, img_url))

            if candidates:
                candidates.sort(reverse=True)
                # 取分数最高的
                return candidates[0][1]
        except Exception:
            time.sleep(1)
    return None


def search_bing_images(query: str) -> str | None:
    """Bing 图片搜索（备用源）"""
    try:
        url = "https://www.bing.com/images/search"
        params = {"q": query, "first": "1", "count": "3"}
        headers = {"User-Agent": USER_AGENT}
        r = requests.get(url, params=params, headers=headers, timeout=10)
        if r.status_code != 200:
            return None
        # 提取 img.src 中 murl 属性的值（原图URL）
        # Bing 把图片信息放在 data-src 或 murl 属性中
        matches = re.findall(r'murl"{1}\s*:\s*"([^"]+)"', r.text)
        if matches:
            # 过滤掉占位图和图标
            for m in matches:
                if any(ext in m.lower() for ext in [".jpg", ".jpeg", ".png", ".webp"]):
                    if "th?id=" not in m:  # Bing 缩略图
                        return m
            return matches[0]
    except Exception:
        pass
    return None


def main():
    import sys
    force = "--force" in sys.argv or "-f" in sys.argv

    products = []
    with open(CSV_PATH, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            products.append(row)

    print(f"共 {len(products)} 个商品")
    print(f"输出目录: {OUTPUT_DIR.resolve()}")
    print()

    # 统计
    success = 0
    skipped = 0
    failed = 0
    fail_list = []

    for idx, product in enumerate(products, 1):
        table = product["product_table"]
        model = product["model_name"]
        brand = product.get("brand", "")
        filename = f"{table}_{safe_filename(model)}.jpg"
        filepath = OUTPUT_DIR / filename

        # 跳过已存在的（除非 --force）
        if not force and filepath.exists() and filepath.stat().st_size > 2000:
            print(f"[{idx:02d}/{len(products)}] ⏭ {model}")
            skipped += 1
            continue
        elif force and filepath.exists():
            filepath.unlink()  # 删除旧文件

        # 搜索关键词策略：优先找官方宣传图/渲染图/商品主图
        # 按质量从高到低排列
        if brand:
            keywords = [
                f"{brand} {model} 官方渲染图",
                f"{brand} {model} 商品主图",
                f"{brand} {model} 官网宣传图",
                f"{model} 官方渲染图",
                f"{model} 商品主图",
                f"{model} 产品渲染图",
                f"{model} 产品海报",
            ]
        else:
            keywords = [
                f"{model} 官方渲染图",
                f"{model} 商品主图",
                f"{model} 产品渲染图",
                f"{model} 官网宣传图",
                f"{model} 产品海报",
                model,
            ]

        img_url = None
        source = ""
        for kw in keywords:
            print(f"[{idx:02d}/{len(products)}] 🔍 {model} (百度)...", end=" ")
            img_url = search_baidu_images(kw)
            if img_url:
                source = "百度"
                print("✅ 找到!")
                break
            print("无结果")

        # 备用：Bing 搜索
        if not img_url:
            for kw in keywords:
                print(f"[{idx:02d}/{len(products)}] 🔍 {model} (Bing)...", end=" ")
                img_url = search_bing_images(kw)
                if img_url:
                    source = "Bing"
                    print("✅ 找到!")
                    break
                print("无结果")

        # 下载
        if img_url:
            if download_img(img_url, filepath):
                size_kb = filepath.stat().st_size / 1024
                print(f"  ✅ 已保存 ({source}, {size_kb:.0f}KB)")
                success += 1
            else:
                print(f"  ❌ 下载失败")
                failed += 1
                fail_list.append(model)
        else:
            print(f"  ⚠️ 未找到图片")
            failed += 1
            fail_list.append(model)

        # 请求间隔，避免被封
        time.sleep(0.5)

    print()
    print("=" * 50)
    print(f"完成！成功: {success}  跳过: {skipped}  失败: {failed}")
    if fail_list:
        print()
        print("以下商品未找到图片，可手动补充：")
        for m in fail_list:
            print(f"  · {m}")
    print()
    print("手动补充方式：")
    print("1. 去京东搜索商品，右键保存图片")
    print(f"2. 放入 {OUTPUT_DIR} 目录")
    print("3. 文件名对照 data/product_specs.csv 中的 image_url 列")


if __name__ == "__main__":
    main()
