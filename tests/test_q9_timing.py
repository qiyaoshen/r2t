"""用模拟时钟核对 Q9 的计时阶段，测试无需连接数据库。"""
from decimal import Decimal
import unittest
from unittest.mock import patch

import r2t.queries.q9.timing as timing
from r2t.queries.q9.data import Q9Row
from r2t.queries.q9.inputs import build_q9_lp_inputs
from r2t.queries.q9.noise import ComponentCandidates, NoisyAmounts


class Q9TimingTests(unittest.TestCase):
    def measure(self, cost_reference=2.0):
        elapsed = 0.0
        seen_seeds = []

        def rows(*, database, batch_size):
            nonlocal elapsed
            self.assertEqual(database, "test_db")
            for line in (1, 2, 3):
                elapsed += 2.0
                yield Q9Row(5, 1, line, Decimal("1"), Decimal("0.5"))

        def build(source):
            nonlocal elapsed
            inputs = build_q9_lp_inputs(source)
            elapsed += 4.0
            return inputs

        def solve(matrix, bounds, thresholds):
            nonlocal elapsed
            self.assertEqual(matrix.shape, (1, 3))
            if bounds[0][1] == 10000:
                self.assertEqual(tuple(thresholds), (2, 4))
                elapsed += 7.0
                return [2.0, 4.0], [3.0, 4.0]
            self.assertEqual(tuple(thresholds), (2,))
            elapsed += 5.0
            return [2.0], [5.0]

        def noise(revenue, cost, *, epsilon, beta, seed):
            nonlocal elapsed
            # 快照与实算值有一个容差内的小差异，能区分加噪读的是哪一份。
            self.assertEqual(tuple(revenue.truncated_values_units), (2.0, 4.0))
            self.assertEqual(tuple(cost.truncated_values_units), (2.0,))
            self.assertEqual((epsilon, beta), (0.8, 0.1))
            seen_seeds.append(seed)
            elapsed += 0.25
            return NoisyAmounts(3.0, 2.0)

        with patch.multiple(timing, perf_counter=lambda: elapsed, iter_q9_rows=rows,
                            build_q9_lp_inputs=build, solve_candidates=solve, privatize_profit=noise):
            result = timing.measure_pass(
                "test_db", ComponentCandidates((2, 4), (2.0, 4.005)),
                ComponentCandidates((2,), (cost_reference,)),
                epsilon=0.8, beta=0.1, seeds=range(41, 44),
            )
        self.assertEqual(seen_seeds, [41, 42, 43])
        return result

    def test_stages_include_first_draw_once(self):
        seconds = self.measure()["seconds"]
        expected = {
            "read": 6.0, "build_estimate": 4.0, "prepare": 10.0,
            "revenue_lp": 7.0, "cost_lp": 5.0, "lp_total": 12.0,
            "noise_batch": 0.75, "noise_mean": 0.25, "from_db_to_first_profit": 22.25,
        }
        for name, value in expected.items():
            with self.subTest(name=name):
                self.assertEqual(seconds[name], value)

    def test_value_outside_snapshot_tolerance_is_rejected(self):
        with self.assertRaises(ValueError):
            self.measure(cost_reference=2.02)
