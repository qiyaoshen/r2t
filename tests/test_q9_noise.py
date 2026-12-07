"""用独立的逐候选公式检查 Q9 组合的预算、随机流和最终差值。"""
import math
import unittest

import numpy as np

from r2t.queries.q9.noise import ComponentCandidates, privatize_profit


class ProfitNoiseTests(unittest.TestCase):
    def test_component_split_and_signed_profit(self):
        revenue = ComponentCandidates((2, 4), (0, 0))
        cost = ComponentCandidates((2, 4, 8), (200, 400, 800))
        noisy = privatize_profit(revenue, cost, epsilon=0.8, beta=0.1, seed=691009)
        children = np.random.SeedSequence(691009).spawn(2)
        expected = []
        for series, child in zip((revenue, cost), children, strict=True):
            rng = np.random.default_rng(child)
            m = len(series.thresholds_units)
            candidates = [0.0]
            for tau, value in zip(*series, strict=True):
                scale = m * tau / 0.4
                candidates.append(value + rng.laplace(0, scale) - scale * math.log(m / 0.05))
            expected.append(max(candidates))
        self.assertEqual(list(noisy), expected)
        self.assertEqual(noisy.profit_units, expected[0] - expected[1])
        self.assertLess(noisy.profit_units, 0)
