from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from nl2sql.dynamic_schema import SchemaCatalog  # noqa: E402
from nl2sql.official_data import (  # noqa: E402
    DEFAULT_OFFICIAL_DDL_PATH,
    DEFAULT_OFFICIAL_TEST_PATH,
    load_jsonl,
)
from nl2sql.official_nl2sql import validate_official_sql  # noqa: E402


REQUIRED_FIELDS = {"id", "query", "predicted_sql", "lantancy"}
PLACEHOLDER_TEAM_IDS = {"team001", "team_id", "your_team_id", "请填写团队id"}
LATENCY_PATTERN = re.compile(r"^(?:0|[1-9]\d*)(?:\.\d+)?s$")
UTF8_BOM = b"\xef\xbb\xbf"


def load_submission_payload(path: Path) -> dict[str, Any]:
    raw = path.read_bytes()
    if raw.startswith(UTF8_BOM):
        raise ValueError("提交 JSON 必须使用 UTF-8 无 BOM 编码，当前文件包含 UTF-8 BOM")
    return json.loads(raw.decode("utf-8"))


def validate_submission(
    payload: Any,
    expected_cases: list[dict[str, Any]],
    catalog: SchemaCatalog,
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []
    if not isinstance(payload, dict):
        return _report([_error("root_type", "提交文件根节点必须是 JSON 对象")], [], 0, 0)

    team_id = str(payload.get("team_id") or "").strip()
    if not team_id:
        errors.append(_error("missing_team_id", "缺少 team_id"))
    elif team_id.lower() in PLACEHOLDER_TEAM_IDS:
        errors.append(_error("placeholder_team_id", f"team_id={team_id} 仍是占位值"))

    results = payload.get("results")
    if not isinstance(results, list):
        return _report(errors + [_error("results_type", "results 必须是数组")], warnings, 0, len(expected_cases))
    if len(results) != len(expected_cases):
        errors.append(
            _error(
                "result_count",
                f"结果数量为 {len(results)}，应为 {len(expected_cases)}",
            )
        )

    ids = [str(item.get("id")) for item in results if isinstance(item, dict)]
    duplicate_ids = sorted({item_id for item_id in ids if ids.count(item_id) > 1})
    if duplicate_ids:
        errors.append(_error("duplicate_id", f"重复 id: {', '.join(duplicate_ids[:10])}"))

    for index, item in enumerate(results):
        if not isinstance(item, dict):
            errors.append(_error("result_type", "结果项必须是对象", index))
            continue
        fields = set(item)
        missing = REQUIRED_FIELDS - fields
        extra = fields - REQUIRED_FIELDS
        if missing:
            errors.append(_error("missing_fields", f"缺少字段: {sorted(missing)}", index))
        if extra:
            errors.append(_error("extra_fields", f"存在额外字段: {sorted(extra)}", index))

        if index < len(expected_cases):
            expected = expected_cases[index]
            expected_id = str(expected.get("id", index))
            expected_query = str(expected.get("query") or expected.get("question") or "")
            if str(item.get("id")) != expected_id:
                errors.append(_error("id_order", f"id 应为 {expected_id}", index))
            if str(item.get("query") or "") != expected_query:
                errors.append(_error("query_mismatch", "query 与官方测试集不一致", index))

        sql = str(item.get("predicted_sql") or "").strip()
        if not sql:
            errors.append(_error("empty_sql", "predicted_sql 为空", index))
        else:
            try:
                validate_official_sql(sql, catalog)
            except Exception as exc:
                errors.append(_error("unsafe_sql", str(exc), index))

        latency = str(item.get("lantancy") or "").strip()
        if not LATENCY_PATTERN.fullmatch(latency):
            errors.append(_error("invalid_latency", f"lantancy 格式无效: {latency!r}", index))

    return _report(errors, warnings, len(results), len(expected_cases))


def _error(code: str, message: str, index: int | None = None) -> dict[str, Any]:
    item: dict[str, Any] = {"code": code, "message": message}
    if index is not None:
        item["index"] = index
    return item


def _report(
    errors: list[dict[str, Any]],
    warnings: list[dict[str, Any]],
    result_count: int,
    expected_count: int,
) -> dict[str, Any]:
    return {
        "valid": not errors,
        "result_count": result_count,
        "expected_count": expected_count,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "errors": errors,
        "warnings": warnings,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="校验官方 613 条预测提交文件")
    parser.add_argument(
        "submission",
        type=Path,
        nargs="?",
        default=PROJECT_ROOT / "output" / "prediction_test_613.json",
    )
    parser.add_argument("--test", type=Path, default=DEFAULT_OFFICIAL_TEST_PATH)
    parser.add_argument(
        "--report",
        type=Path,
        default=PROJECT_ROOT / "reports" / "submission_validation_report.json",
    )
    return parser.parse_args()


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = parse_args()
    payload = load_submission_payload(args.submission)
    report = validate_submission(
        payload,
        load_jsonl(args.test),
        SchemaCatalog.from_ddl(DEFAULT_OFFICIAL_DDL_PATH),
    )
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Valid: {report['valid']}")
    print(f"Results: {report['result_count']}/{report['expected_count']}")
    print(f"Errors: {report['error_count']}")
    for item in report["errors"][:20]:
        position = f" index={item['index']}" if "index" in item else ""
        print(f"- {item['code']}{position}: {item['message']}")
    print(f"Report: {args.report}")
    raise SystemExit(0 if report["valid"] else 1)


if __name__ == "__main__":
    main()
