import json
import tempfile
import unittest
from pathlib import Path

from scripts.prepare_submission import PROJECT_ROOT, release_blockers, should_include


class ReleasePackageTests(unittest.TestCase):
    def test_includes_selected_final_artifacts(self):
        self.assertTrue(should_include(PROJECT_ROOT / "output" / "prediction_test_613.json"))
        self.assertTrue(
            should_include(PROJECT_ROOT / "output" / "prediction_val_flash_200.json")
        )
        self.assertTrue(
            should_include(PROJECT_ROOT / "reports" / "submission_validation_report.json")
        )
        self.assertTrue(
            should_include(PROJECT_ROOT / "output" / "pdf" / "20260001+张三+FinalProject报告.pdf")
        )

    def test_excludes_secrets_runtime_and_drafts(self):
        excluded = [
            PROJECT_ROOT / ".env",
            PROJECT_ROOT / "output" / "run.log",
            PROJECT_ROOT / "output" / "run.pid",
            PROJECT_ROOT / "competition.db",
            PROJECT_ROOT / "tmp" / "pdfs" / "page.png",
            PROJECT_ROOT / "output" / "pdf" / "NL2SQL_FinalProject报告_待填写.pdf",
        ]
        self.assertTrue(all(not should_include(path) for path in excluded))

    def test_final_release_gate_requires_profile_validation_and_pdf(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            profile = root / "profile.json"
            validation = root / "validation.json"
            profile.write_text(
                json.dumps(
                    {
                        "submitter_name": "请填写姓名",
                        "submitter_id": "请填写学号",
                        "team_members": "请填写成员",
                        "team_division": "请填写分工",
                        "personal_reflection": "请本人填写",
                    }
                ),
                encoding="utf-8",
            )
            validation.write_text(json.dumps({"valid": False}), encoding="utf-8")
            blockers = release_blockers(profile, validation, [])
        self.assertIn("profile_incomplete", blockers)
        self.assertIn("submission_invalid", blockers)
        self.assertIn("final_pdf_missing", blockers)


if __name__ == "__main__":
    unittest.main()
