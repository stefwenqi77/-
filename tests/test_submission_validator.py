import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from nl2sql.dynamic_schema import ColumnSchema, SchemaCatalog, TableSchema
from scripts.validate_official_submission import load_submission_payload, validate_submission


class SubmissionValidatorTests(unittest.TestCase):
    def setUp(self):
        self.catalog = SchemaCatalog(
            [TableSchema("products", (ColumnSchema("品牌", "TEXT"),))]
        )
        self.cases = [{"id": "0", "query": "查询品牌"}]

    def test_accepts_complete_safe_submission(self):
        payload = {
            "team_id": "REAL_TEAM_9",
            "results": [
                {
                    "id": "0",
                    "query": "查询品牌",
                    "predicted_sql": "SELECT 品牌 FROM products",
                    "lantancy": "0.012s",
                }
            ],
        }
        report = validate_submission(payload, self.cases, self.catalog)
        self.assertTrue(report["valid"])
        self.assertEqual([], report["errors"])

    def test_rejects_placeholder_team_duplicate_id_and_unsafe_sql(self):
        payload = {
            "team_id": "TEAM001",
            "results": [
                {
                    "id": "0",
                    "query": "查询品牌",
                    "predicted_sql": "DELETE FROM products",
                    "lantancy": "bad",
                },
                {
                    "id": "0",
                    "query": "重复",
                    "predicted_sql": "",
                    "lantancy": "-1s",
                },
            ],
        }
        report = validate_submission(payload, self.cases, self.catalog)
        self.assertFalse(report["valid"])
        codes = {item["code"] for item in report["errors"]}
        self.assertTrue(
            {"placeholder_team_id", "result_count", "duplicate_id", "unsafe_sql"}.issubset(codes)
        )

    def test_submission_loader_rejects_utf8_bom(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "prediction.json"
            path.write_text('{"team_id":"test","results":[]}', encoding="utf-8-sig")

            with self.assertRaisesRegex(ValueError, "UTF-8 BOM"):
                load_submission_payload(path)


if __name__ == "__main__":
    unittest.main()
