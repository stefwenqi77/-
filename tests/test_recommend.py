"""多维推荐排序引擎测试."""

import unittest

from nl2sql.recommend import (
    SCENE_PROFILES,
    _chip_score,
    _cpu_score,
    _earphone_perf_score,
    detect_scene,
    explain_recommendation,
    normalize_scores,
    rank_products,
    score_and_rank,
)


class TestSceneDetection(unittest.TestCase):
    def test_detect_student(self):
        self.assertEqual(detect_scene("学生党想买个笔记本"), "student")
        self.assertEqual(detect_scene("考研党推荐什么手机"), "student")
        self.assertEqual(detect_scene("适合学生的耳机推荐"), "student")

    def test_detect_business(self):
        self.assertEqual(detect_scene("商务办公用什么笔记本"), "business")
        self.assertEqual(detect_scene("经常出差轻薄的电脑推荐"), "business")

    def test_detect_gaming(self):
        self.assertEqual(detect_scene("打游戏推荐什么手机"), "gaming")
        self.assertEqual(detect_scene("玩原神不卡的手机"), "gaming")

    def test_detect_photography(self):
        self.assertEqual(detect_scene("拍照好的手机推荐"), "photography")
        self.assertEqual(detect_scene("自拍好看的手机"), "photography")

    def test_detect_commute(self):
        self.assertEqual(detect_scene("通勤用的耳机推荐"), "commute")
        self.assertEqual(detect_scene("日常上下班戴的耳机"), "commute")

    def test_detect_default(self):
        self.assertEqual(detect_scene("推荐一款手机"), "general")
        self.assertEqual(detect_scene("帮我看看有什么好的笔记本"), "general")


class TestPerformanceScoring(unittest.TestCase):
    def test_chip_score_known(self):
        self.assertGreater(_chip_score("A17 Pro"), 0.95)
        self.assertGreater(_chip_score("Snapdragon 8 Gen 3"), 0.90)
        self.assertGreater(_chip_score("A16 Bionic"), 0.80)

    def test_chip_score_mid_range(self):
        score = _chip_score("Snapdragon 7 Gen 1")
        self.assertGreater(score, 0.40)
        self.assertLess(score, 0.60)

    def test_chip_score_unknown(self):
        self.assertAlmostEqual(_chip_score(""), 0.40)
        self.assertAlmostEqual(_chip_score("UnknownChip XYZ"), 0.40)

    def test_cpu_score_known(self):
        self.assertGreater(_cpu_score("Ryzen 7 7840HS"), 0.80)
        self.assertGreater(_cpu_score("Core i7-13700H"), 0.75)

    def test_cpu_score_case_insensitive(self):
        self.assertAlmostEqual(
            _cpu_score("RYZEN 7 7840HS"),
            _cpu_score("ryzen 7 7840hs"),
        )

    def test_earphone_perf_score_with_nc(self):
        self.assertGreater(
            _earphone_perf_score({"noise_cancelling": "是", "price": 1500}),
            0.60,
        )

    def test_earphone_perf_score_budget(self):
        self.assertLess(
            _earphone_perf_score({"noise_cancelling": "否", "price": 200}),
            0.40,
        )


class TestNormalization(unittest.TestCase):
    def setUp(self):
        self.phone_rows = [
            {"model_name": "廉价机", "brand": "X", "price": 1000, "battery_capacity": 4000,
             "chip": "Snapdragon 7 Gen 1", "stock": 30, "sales": 100, "rating": 4.0},
            {"model_name": "旗舰机", "brand": "Y", "price": 5000, "battery_capacity": 5000,
             "chip": "A17 Pro", "stock": 50, "sales": 800, "rating": 4.8},
            {"model_name": "中端机", "brand": "Z", "price": 3000, "battery_capacity": 4500,
             "chip": "Snapdragon 8 Gen 2", "stock": 10, "sales": 400, "rating": 4.5},
        ]

    def test_normalize_adds_score_fields(self):
        result = normalize_scores(self.phone_rows, "phone_info")
        for row in result:
            self.assertIn("_score_price", row)
            self.assertIn("_score_perf", row)
            self.assertIn("_score_battery", row)
            self.assertIn("_score_rating", row)
            self.assertIn("_score_sales", row)
            self.assertIn("_score_stock", row)

    def test_price_score_cheaper_is_higher(self):
        result = normalize_scores(self.phone_rows, "phone_info")
        self.assertGreater(result[0]["_score_price"], result[1]["_score_price"])

    def test_perf_score_flagship_is_higher(self):
        result = normalize_scores(self.phone_rows, "phone_info")
        self.assertGreater(result[1]["_score_perf"], result[0]["_score_perf"])


class TestRankProducts(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"model_name": "便宜续航机", "price": 1500, "battery_life": 10,
             "noise_cancelling": "否", "stock": 40, "sales": 200, "rating": 4.2},
            {"model_name": "高端降噪机", "price": 2000, "battery_life": 8,
             "noise_cancelling": "是", "stock": 50, "sales": 600, "rating": 4.8},
            {"model_name": "中端均衡机", "price": 800, "battery_life": 7,
             "noise_cancelling": "是", "stock": 20, "sales": 350, "rating": 4.5},
        ]
        normalize_scores(self.rows, "earphone_info")

    def test_rank_adds_total_score(self):
        ranked = rank_products(self.rows, "student", top_n=3)
        for row in ranked:
            self.assertIn("_score_total", row)
            self.assertGreaterEqual(row["_score_total"], 0)
            self.assertLessEqual(row["_score_total"], 1)

    def test_student_prefers_cheaper(self):
        ranked = rank_products(self.rows, "student", top_n=3)
        # 最便宜的应该排在最前面（学生场景价格权重 0.50）
        self.assertEqual(ranked[0]["model_name"], "中端均衡机")

    def test_business_prefers_battery_and_rating(self):
        ranked = rank_products(self.rows, "business", top_n=3)
        # 商务场景续航+评分权重最高 (0.30 + 0.20)
        self.assertEqual(ranked[0]["model_name"], "便宜续航机")

    def test_top_n_truncation(self):
        ranked = rank_products(self.rows, "general", top_n=2)
        self.assertEqual(len(ranked), 2)


class TestExplainRecommendation(unittest.TestCase):
    def test_explanation_non_empty(self):
        row = {
            "_score_price": 0.9, "_score_perf": 0.4,
            "_score_battery": 0.6, "_score_rating": 0.7,
            "_score_sales": 0.5, "_score_stock": 0.8,
        }
        reason = explain_recommendation(row, "student")
        self.assertIn("价格亲民", reason)


class TestFullPipeline(unittest.TestCase):
    def test_score_and_rank_earphone_student(self):
        rows = [
            {"model_name": "便宜续航机", "price": 1500, "battery_life": 10,
             "noise_cancelling": "否", "stock": 40, "sales": 200, "rating": 4.2},
            {"model_name": "高端降噪机", "price": 2000, "battery_life": 8,
             "noise_cancelling": "是", "stock": 50, "sales": 600, "rating": 4.8},
            {"model_name": "中端均衡机", "price": 800, "battery_life": 7,
             "noise_cancelling": "是", "stock": 20, "sales": 350, "rating": 4.5},
        ]
        ranked, scene = score_and_rank(
            rows, "学生党预算有限推荐耳机", "earphone_info", top_n=3
        )
        self.assertEqual(scene, "student")
        self.assertEqual(len(ranked), 3)
        self.assertIn("_score_total", ranked[0])

    def test_score_and_rank_default_scene(self):
        rows = [
            {"model_name": "A", "price": 3000, "battery_capacity": 4500,
             "chip": "A16 Bionic", "stock": 20, "sales": 300, "rating": 4.5},
            {"model_name": "B", "price": 2000, "battery_capacity": 5000,
             "chip": "Snapdragon 8 Gen 2", "stock": 30, "sales": 500, "rating": 4.6},
        ]
        ranked, scene = score_and_rank(
            rows, "推荐一款手机", "phone_info", top_n=2
        )
        self.assertEqual(scene, "general")
        self.assertEqual(len(ranked), 2)


if __name__ == "__main__":
    unittest.main()
