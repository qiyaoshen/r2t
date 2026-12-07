"""COUNT 单位、归属及公开候选测试，使用可手算的两客户样本。"""

from r2t.queries.q3.domain import bounds_for_dataset

from contextlib import redirect_stdout
from decimal import Decimal
import io
import unittest

import numpy as np

from r2t.queries.q3.validation import check_count_thresholds
from r2t.config import get_experiment_config
from r2t.core.lp import solve_truncation_lp
from r2t.queries.q3.sum import build_q3_lp_inputs
from r2t.queries.q3.count import build_q3_count_lp_inputs, q3_count_sensitivity_bound
from r2t.core.mechanism import generate_thresholds


class CountTests(unittest.TestCase):
    def setUp(self):
        self.rows = [(13, 100, 1), (13, 100, 2), (99, 200, 1)]

    def test_unit_weights_and_shared_sum_membership(self):
        matrix, bounds = build_q3_count_lp_inputs(self.rows)
        sum_matrix, _ = build_q3_lp_inputs([(*row, Decimal("12.3456")) for row in self.rows])
        np.testing.assert_array_equal(matrix.toarray(), [[1, 1, 0], [0, 0, 1]])
        np.testing.assert_array_equal(matrix.toarray(), sum_matrix.toarray())
        self.assertEqual(bounds, [(0, 1)] * 3)

    def test_hand_calculated_caps(self):
        matrix, bounds = build_q3_count_lp_inputs(self.rows)
        for tau, expected in ((0, 0), (1, 2), (2, 3), (4, 3)):
            with self.subTest(tau=tau):
                self.assertAlmostEqual(-solve_truncation_lp(matrix, bounds, tau).fun, expected)

    def test_public_bounds_and_candidate_counts(self):
        for scale, bound, count in (("0.01", 105000, 17), ("0.125", 1312500, 21)):
            with self.subTest(scale=scale):
                self.assertEqual(q3_count_sensitivity_bound(bounds_for_dataset(get_experiment_config(scale))), bound)
                self.assertEqual(len(generate_thresholds(bound)), count)

    def test_all_candidate_validation(self):
        with redirect_stdout(io.StringIO()):
            check_count_thresholds(self.rows, 3, (2, 4))


if __name__ == "__main__":
    unittest.main()
