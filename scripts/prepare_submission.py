"""Create a clean submission zip for the NL2SQL project."""
from __future__ import annotations

import argparse
import json
import sys
import zipfile
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORT_PROFILE = PROJECT_ROOT / "reports" / "report_profile.json"
SUBMISSION_REPORT = PROJECT_ROOT / "reports" / "submission_validation_report.json"

EXCLUDED_DIRS = {
    ".git",
    ".pytest_cache",
    "__pycache__",
    "archive",
    "dist",
    "output",
    "tmp",
    ".worktrees",
}

EXCLUDED_FILES = {
    ".env",
    "products.db",
}

EXCLUDED_SUFFIXES = {
    ".db",
    ".pyc",
    ".log",
    ".pid",
}

ALLOWED_OUTPUT_FILES = {
    Path("output/prediction_test_613.json"),
    Path("output/prediction_test_metrics_613.json"),
    Path("output/prediction_val_flash_200.json"),
    Path("output/prediction_val_flash_metrics_200.json"),
}


def _configure_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def should_include(path: Path) -> bool:
    relative = path.relative_to(PROJECT_ROOT)
    relative_posix = Path(relative.as_posix())
    if relative_posix in ALLOWED_OUTPUT_FILES:
        return True
    if (
        relative_posix.parts[:2] == ("output", "pdf")
        and path.name.endswith("FinalProject报告.pdf")
        and "待填写" not in path.name
    ):
        return True
    rel_parts = relative.parts
    if any(part in EXCLUDED_DIRS for part in rel_parts):
        return False
    if path.name in EXCLUDED_FILES:
        return False
    if path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    if "待填写" in path.name or path.name in {"report_profile.json", "FinalProject报告草稿.md"}:
        return False
    return True


def release_blockers(
    profile_path: Path,
    validation_path: Path,
    final_pdfs: list[Path],
) -> list[str]:
    blockers: list[str] = []
    profile = json.loads(profile_path.read_text(encoding="utf-8-sig")) if profile_path.exists() else {}
    validation = (
        json.loads(validation_path.read_text(encoding="utf-8-sig"))
        if validation_path.exists()
        else {}
    )
    required_profile_fields = (
        "submitter_name",
        "submitter_id",
        "team_members",
        "team_division",
        "personal_reflection",
    )
    profile_complete = all(
        profile.get(key)
        and "请填写" not in str(profile[key])
        and "请本人" not in str(profile[key])
        for key in required_profile_fields
    )
    if not profile_complete:
        blockers.append("profile_incomplete")
    if not validation.get("valid"):
        blockers.append("submission_invalid")
    if not final_pdfs:
        blockers.append("final_pdf_missing")
    return blockers


def create_submission_zip(final: bool = False) -> Path:
    output_dir = PROJECT_ROOT / "dist"
    output_dir.mkdir(exist_ok=True)
    final_pdfs = [
        path
        for path in (PROJECT_ROOT / "output" / "pdf").glob("*FinalProject报告.pdf")
        if "待填写" not in path.name
    ]
    if final:
        blockers = release_blockers(REPORT_PROFILE, SUBMISSION_REPORT, final_pdfs)
        if blockers:
            raise RuntimeError("正式发布门禁未通过: " + ", ".join(blockers))
        zip_path = output_dir / "NL2SQL商品问答系统_V8_正式提交包.zip"
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        zip_path = output_dir / f"NL2SQL商品问答系统_预览包_{stamp}.zip"

    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for path in PROJECT_ROOT.rglob("*"):
            if path == zip_path or not path.is_file():
                continue
            if not should_include(path):
                continue
            zf.write(path, path.relative_to(PROJECT_ROOT))

    return zip_path


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="创建清理后的 NL2SQL 发布包")
    parser.add_argument("--final", action="store_true", help="启用实名PDF与613校验硬门禁")
    return parser.parse_args()


def main() -> None:
    _configure_console()
    args = parse_args()
    try:
        zip_path = create_submission_zip(final=args.final)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from exc
    print("Submission package created:")
    print(zip_path)
    print("")
    print("Excluded: .env, .git, generated databases, raw outputs, archive, caches and logs.")


if __name__ == "__main__":
    main()

