"""用手算利润和单次机制核对固定预算下的重复试验。"""
import unittest
from unittest.mock import patch

from r2t.queries.q9.evaluation import evaluate_profit
from r2t.queries.q9.noise import ComponentCandidates, NoisyAmounts, privatize_profit


class ProfitEvaluationTests(unittest.TestCase):
    revenue = ComponentCandidates((2, 4), (200, 400))
    cost = ComponentCandidates((2, 4), (100, 200))

    def evaluate(self, num_runs=3, seed=691009, truth=100):
        return evaluate_profit(self.revenue, self.cost, true_profit_units=truth,
                               epsilon=0.8, beta=0.1, num_runs=num_runs, seed=seed)

    def test_replay_first_trial_and_extend_batch(self):
        single = privatize_profit(self.revenue, self.cost, epsilon=0.8, beta=0.1, seed=691009)
        report = self.evaluate()
        first = report["runs"][0]
        self.assertEqual((first["revenue_units"], first["cost_units"]), tuple(single))
        self.assertEqual(first["profit_units"], single.profit_units)
        self.assertEqual(report, self.evaluate())
        self.assertEqual(report["runs"], self.evaluate(num_runs=5)["runs"][:3])
        self.assertEqual([r["run"] for r in report["runs"]], [1, 2, 3])
        self.assertEqual(len({r["profit_units"] for r in report["runs"]}), 3)

    def test_generated_root_seed_replays_batch(self):
        report = self.evaluate(seed=None)
        self.assertEqual(report, self.evaluate(seed=report["seed"]))

    def test_signed_profits_and_outlier_enter_both_statistics(self):
        draws = [NoisyAmounts(30, 50), NoisyAmounts(300, 200), NoisyAmounts(10150, 50)]
        with patch("r2t.queries.q9.evaluation.privatize_profit", side_effect=draws):
            report = self.evaluate()
        self.assertEqual([r["profit_units"] for r in report["runs"]], [-20, 100, 10100])
        self.assertEqual([r["relative_error"] for r in report["runs"]], [1.2, 0.0, 100.0])
        self.assertEqual(report["summary"]["median_relative_error"], 1.2)
        self.assertAlmostEqual(report["summary"]["mean_relative_error"], 101.2 / 3)

    def test_negative_and_zero_truth(self):
        with patch("r2t.queries.q9.evaluation.privatize_profit", return_value=NoisyAmounts(30, 50)):
            negative = self.evaluate(num_runs=1, truth=-100)
            zero = self.evaluate(num_runs=1, truth=0)
        self.assertEqual(negative["runs"][0]["relative_error"], 0.8)
        self.assertEqual(zero["runs"][0]["absolute_error_units"], 20)
        self.assertIsNone(zero["runs"][0]["relative_error"])
        self.assertIsNone(zero["summary"]["median_relative_error"])
        self.assertIsNone(zero["summary"]["mean_relative_error"])

    def test_invalid_run_counts(self):
        for count in (0, -1, 1.5, True):
            with self.subTest(count=count), self.assertRaises(ValueError):
                self.evaluate(num_runs=count)
