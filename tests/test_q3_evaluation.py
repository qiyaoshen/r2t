"""用手算样本验证评估统计，避免把误差统计错误误判为算法效果。"""

import unittest

from r2t.experiments.metrics import summarize_errors


class EvaluationTests(unittest.TestCase):
    def test_hand_calculated_errors_and_zero_fraction(self):
        # 真实值 10，误差比例依次为 1、0、0.5、0.5。
        result = summarize_errors([0.0, 10.0, 5.0, 15.0], 10.0)
        self.assertEqual(result, {
            "num_runs": 4, "zero_count": 1, "zero_fraction": 0.25,
            "mean_relative_error": 0.5, "median_relative_error": 0.5,
        })

    def test_extreme_result_is_retained(self):
        result = summarize_errors([10.0, 10.0, 1010.0], 10.0)
        self.assertAlmostEqual(result["mean_relative_error"], 100 / 3)
        self.assertEqual(result["median_relative_error"], 0)

    def test_all_zero_answers_have_full_relative_error(self):
        result = summarize_errors([0.0, 0.0], 10.0)
        for key in ("zero_fraction", "mean_relative_error", "median_relative_error"):
            self.assertEqual(result[key], 1)

    def test_unit_scaling_does_not_change_relative_statistics(self):
        self.assertEqual(
            summarize_errors([0.0, 10.0, 15.0], 10.0),
            summarize_errors([0.0, 100000.0, 150000.0], 100000.0),
        )

    def test_invalid_inputs_are_rejected(self):
        for truth in (0, -1, float("nan"), float("inf")):
            with self.subTest(truth=truth), self.assertRaises(ValueError):
                summarize_errors([1.0], truth)
        for answers in ([], [-1.0], [float("nan")], [float("inf")]):
            with self.subTest(answers=answers), self.assertRaises(ValueError):
                summarize_errors(answers, 10.0)


if __name__ == "__main__":
    unittest.main()
