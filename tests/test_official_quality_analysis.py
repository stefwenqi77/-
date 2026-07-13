from __future__ import annotations

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from scripts.analyze_official_predictions import _load_json, analyze_predictions


class OfficialQualityAnalysisTests(unittest.TestCase):
    def test_two_row_fixture_reports_core_quality_metrics(self):
        predictions = {
            "team_id": "test-team",
            "results": [
                {
                    "id": "q1",
                    "query": "查询所有耳机",
                    "predicted_sql": "SELECT * FROM headphones",
                    "lantancy": "1.0s",
                },
                {
                    "id": "q2",
                    "query": "查询耳机和价格",
                    "predicted_sql": (
                        "SELECT h.型号, p.官方指导价_元 FROM headphones h "
                        "JOIN computer_join_price p ON h.型号 = p.型号"
                    ),
                    "lantancy": "3.0s",
                },
                {
                    "id": "q3",
                    "query": "无效 SQL",
                    "predicted_sql": "SELECT FROM",
                    "lantancy": "2.0s",
                },
            ],
        }

        report = analyze_predictions(predictions, candidate_counts=[1, 2, 3])

        self.assertEqual(3, report["count"])
        self.assertEqual(3, report["unique_sql"])
        self.assertEqual(2.0, report["latency_seconds"]["p50"])
        self.assertEqual(2.9, report["latency_seconds"]["p95"])
        self.assertEqual(1, report["sql_patterns"]["join"])
        self.assertEqual(1, report["parse_errors"])
        self.assertEqual(2.0, report["candidate_tables"]["mean"])

    def test_load_json_accepts_utf8_bom(self):
        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "prediction.json"
            path.write_text('{"team_id":"test"}', encoding="utf-8-sig")

            self.assertEqual("test", _load_json(path)["team_id"])


if __name__ == "__main__":
    unittest.main()
