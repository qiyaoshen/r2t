"""验证公开上限推导、裁剪边界，以及同一样本上的误差比较。"""

from r2t.queries.q3.domain import bounds_for_dataset

import copy
import unittest

from r2t.queries.q3.postprocessing import compare_report
from r2t.experiments.metrics import summarize_errors
from r2t.config import get_experiment_config
from r2t.queries.q3.units import MONEY_SCALE
from r2t.queries.q3.domain import q3_answer_upper_bound
from r2t.core.mechanism import clip_to_public_range


class PostprocessingTests(unittest.TestCase):
    def test_public_answer_bounds_in_integer_units(self):
        self.assertEqual(q3_answer_upper_bound(bounds_for_dataset(get_experiment_config("0.01"))), 110250000000000)
        self.assertEqual(q3_answer_upper_bound(bounds_for_dataset(get_experiment_config("0.125"))), 1378125000000000)

    def test_inside_outside_and_zero_width(self):
        for value, expected in ((-3.5, 0), (0, 0), (2.75, 2.75), (10, 10), (100, 10)):
            with self.subTest(value=value):
                self.assertEqual(clip_to_public_range(value, 10), expected)
        self.assertEqual(clip_to_public_range(10, 0), 0)

    def test_absolute_error_cannot_increase_for_truth_in_range(self):
        for truth in (0, 1.5, 10):
            for raw in (-100, 0, 3.25, 10, 1000):
                self.assertLessEqual(abs(clip_to_public_range(raw, 10) - truth), abs(raw - truth))

    def test_invalid_values_are_rejected(self):
        for answer in (float("nan"), float("inf"), -float("inf")):
            with self.assertRaises(ValueError):
                clip_to_public_range(answer, 10)
        for upper in (-1, 2 ** 53 + 1):
            with self.assertRaises(ValueError):
                clip_to_public_range(1, upper)
        for upper in (True, 10.0):
            with self.assertRaises(TypeError):
                clip_to_public_range(1, upper)

    def test_count_clips_using_public_line_capacity(self):
        raw = [2.5, 30.]
        report = {
            "aggregation": "count", "unit_scale": 1, "value_unit": "count",
            "public_bounds": {"max_orders": 2, "max_lines_per_order": 7, "max_line_contribution": "105000"},
            "true_units": 10, "beta": 0.1, "thresholds_units": [2, 4, 8, 16],
            "experiments": [{"epsilon": 0.8, "answers_units": raw, "summary": summarize_errors(raw, 10)}],
        }
        result = compare_report(report)
        self.assertEqual(result["answer_upper_bound_units"], 14)
        self.assertEqual(result["comparisons"][0]["clipped_answers_units"], [2.5, 14])
        self.assertNotIn("money_scale", result)
        with self.assertRaises(ValueError):
            compare_report({**report, "unit_scale": MONEY_SCALE})

    def test_paired_report_uses_saved_bounds_and_keeps_original(self):
        # 公开上界为 10 个整数单位，真实值为 5；原样本 0、5、100 → 0、5、10。
        report = {
            "money_scale": MONEY_SCALE,
            "public_bounds": {"max_orders": 1, "max_lines_per_order": 1, "max_line_contribution": "0.0010"},
            "true_units": 5, "beta": 0.1, "thresholds_units": [2, 4, 8, 16],
            "experiments": [{"epsilon": 0.8, "answers_units": [0., 5., 100.],
                             "summary": summarize_errors([0., 5., 100.], 5)}],
        }
        original = copy.deepcopy(report)
        result = compare_report(report)
        self.assertEqual(report, original)
        self.assertEqual(result["answer_upper_bound_units"], 10)
        item = result["comparisons"][0]
        self.assertEqual(item["clipped_answers_units"], [0, 5, 10])
        self.assertEqual(item["changed_count"], 1)
        self.assertAlmostEqual(item["clipped_summary"]["mean_relative_error"], 2 / 3)
        report["true_units"] = 11
        with self.assertRaises(ValueError):
            compare_report(report)


if __name__ == "__main__":
    unittest.main()
