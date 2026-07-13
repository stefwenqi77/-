"""初赛提交文件生成脚本

输入: 测试集 JSON ({"data": [{"id": "...", "question": "..."}]}) 或 JSONL
输出: {"team_id": "...", "results": [{"id": "...", "query": "...", "predicted_sql": "...", "lantancy": "..."}]}

用法:
    python scripts/submit_predict.py --input test.json --output submission.json --team-id TEAM001
    python scripts/submit_predict.py --input test.json --team-id MYTEAM --workers 8 --limit 10
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from time import perf_counter
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.config import deepseek_api_key, deepseek_model
from nl2sql.dynamic_schema import SchemaCatalog
from nl2sql.official_data import (
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_XLSX_DIR,
    initialize_official_sample_database,
)
from nl2sql.official_nl2sql import OfficialDeepSeekGenerator


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="生成初赛提交 JSON")
    parser.add_argument("--input", type=Path, required=True, help="测试集 JSON 或 JSONL 文件")
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "output" / "submission.json")
    parser.add_argument("--ddl", type=Path, default=DEFAULT_OFFICIAL_DDL_PATH)
    parser.add_argument("--team-id", default="请替换为真实团队ID")
    parser.add_argument("--model", default=None, help="模型名，默认 .env 配置或 deepseek-v4-flash")
    parser.add_argument("--limit", type=int, default=0, help="仅处理前 N 条，0=全部")
    parser.add_argument("--workers", type=int, default=4, help="并发数")
    parser.add_argument("--timeout", type=int, default=15)
    return parser.parse_args()


def load_questions(path: Path) -> list[dict[str, Any]]:
    text = path.read_text(encoding="utf-8-sig").strip()
    if text.startswith("{"):
        payload = json.loads(text)
        if isinstance(payload, list):
            return payload
        for key in ("data", "questions", "samples", "queries"):
            if isinstance(payload.get(key), list):
                return payload[key]
        raise ValueError("JSON 对象中未找到 data/questions/samples/queries 数组")
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def extract_question(item: dict[str, Any]) -> tuple[str, str]:
    qid = str(item.get("id") or item.get("qid") or "")
    text = str(item.get("question") or item.get("query") or item.get("text") or "")
    if not qid:
        raise ValueError(f"记录缺少 id 字段: {item}")
    if not text:
        raise ValueError(f"记录 {qid} 缺少 question 字段")
    return qid, text


def predict_one(
    qid: str,
    question: str,
    generator: OfficialDeepSeekGenerator,
) -> dict[str, Any]:
    started = perf_counter()
    try:
        plan = generator.generate_sql(question)
        sql = plan.sql
        repair = plan.repair_count
    except Exception as exc:
        sql = ""
        repair = 0
        print(f"[FAIL] {qid}: {exc}", file=sys.stderr)
    elapsed = max(perf_counter() - started, 0.001)
    return {
        "id": qid,
        "query": question,
        "predicted_sql": sql,
        "lantancy": f"{elapsed:.3f}s",
    }


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()

    api_key = deepseek_api_key()
    if not api_key:
        raise SystemExit("未配置 DEEPSEEK_API_KEY，请在 .env 中设置")

    questions = load_questions(args.input)
    if args.limit > 0:
        questions = questions[: args.limit]
    print(f"加载 {len(questions)} 条问题")

    catalog = SchemaCatalog.from_ddl(args.ddl).with_xlsx_values(DEFAULT_OFFICIAL_XLSX_DIR)
    model = args.model or deepseek_model()
    generator = OfficialDeepSeekGenerator(
        api_key=api_key,
        catalog=catalog,
        model=model,
        timeout=max(1, args.timeout),
    )
    print(f"模型: {model}  |  {len(catalog.tables)} 表  |  并发: {args.workers}")

    results: list[dict[str, Any] | None] = [None] * len(questions)

    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as executor:
        futures = {}
        for index, item in enumerate(questions):
            qid, question = extract_question(item)
            futures[executor.submit(predict_one, qid, question, generator)] = index

        for future in as_completed(futures):
            index = futures[future]
            row = future.result()
            results[index] = row
            print(f"[{len([r for r in results if r])}/{len(questions)}] "
                  f"{row['lantancy']}  {row['query'][:50]}")

    submission = {
        "team_id": args.team_id,
        "results": [r for r in results if r is not None],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(submission, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n提交文件: {args.output}")
    print(f"共 {len(submission['results'])} 条结果")


if __name__ == "__main__":
    main()
