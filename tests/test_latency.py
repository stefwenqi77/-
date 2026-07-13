import json
import tempfile
import unittest
from pathlib import Path

from nl2sql.latency import (
    load_official_metrics,
    preliminary_latency_score,
    semifinal_latency_score,
    summarize_latencies,
)


class LatencyScoreTests(unittest.TestCase):
    def test_preliminary_score_boundaries(self):
        self.assertEqual(1.0, preliminary_latency_score(0.5))
        self.assertAlmostEqual(0.75, preliminary_latency_score(1.0))
        self.assertAlmostEqual(0.25, preliminary_latency_score(2.0))
        self.assertEqual(0.0, preliminary_latency_score(2.1))

    def test_semifinal_score_boundaries(self):
        self.assertEqual(1.0, semifinal_latency_score(1.0))
        self.assertAlmostEqual(0.5, semifinal_latency_score(2.0))
        self.assertEqual(0.0, semifinal_latency_score(4.0))

    def test_latency_summary(self):
        summary = summarize_latencies([0.1, 0.2, 0.3, 0.4, 0.5])
        self.assertAlmostEqual(0.3, summary["average"])
        self.assertAlmostEqual(0.3, summary["p50"])
        self.assertAlmostEqual(0.48, summary["p95"])
        self.assertAlmostEqual(0.5, summary["max"])

    def test_load_official_metrics_uses_successful_dynamic_rows(self):
        payload = {
            "metrics": [
                {"success": True, "first_token_seconds": 1.0, "sql_latency_seconds": 1.5},
                {"success": True, "first_token_seconds": 3.0, "sql_latency_seconds": 4.5},
                {"success": False, "first_token_seconds": 99.0, "sql_latency_seconds": 99.0},
            ]
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "metrics.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            summary = load_official_metrics(path)
        self.assertEqual(2, summary["successful"])
        self.assertEqual(2.0, summary["first_token"]["p50"])
        self.assertEqual(2.9, summary["first_token"]["p95"])
        self.assertEqual(3.0, summary["sql"]["p50"])


if __name__ == "__main__":
    unittest.main()
