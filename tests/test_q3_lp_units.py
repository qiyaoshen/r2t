"""用可手算的小数据验证 LP 单位接入，防止漏换算或重复换算。"""

import unittest
from decimal import Decimal

import numpy as np

from r2t.queries.q3.validation import MONEY_TOLERANCE, UNIT_TOLERANCE, solve_and_check, summarize_customers
from r2t.core.lp import solve_truncation_lp
from r2t.queries.q3.units import MONEY_SCALE, to_integer_units
from r2t.queries.q3.sum import build_q3_lp_inputs


class LPUnitTests(unittest.TestCase):
    def setUp(self):
        # 客户 13 合计 10.0003，客户 99 合计 3.25。
        self.rows = [
            (13, 100, 1, Decimal("6.0001")),
            (13, 100, 2, Decimal("4.0002")),
            (99, 200, 1, Decimal("3.25")),
        ]
        self.A, self.bounds = build_q3_lp_inputs(self.rows)

    def test_bounds_are_scaled_once_and_membership_is_unchanged(self):
        np.testing.assert_array_equal(self.A.toarray(), [[1, 1, 0], [0, 0, 1]])
        self.assertEqual(self.bounds, [(0, 60001), (0, 40002), (0, 32500)])
        self.assertEqual(self.rows[0][3], Decimal("6.0001"))

    def test_hand_calculated_answers_and_constraints(self):
        totals = summarize_customers(self.rows)
        cases = {"0": "0", "5": "8.25", "8": "11.25", "10.0003": "13.2503"}
        for tau, expected in cases.items():
            with self.subTest(tau=tau):
                result, reference, error_units = solve_and_check(
                    self.A, self.bounds, totals, Decimal(tau)
                )
                self.assertEqual(reference, Decimal(expected))
                self.assertLessEqual(
                    abs(-result.fun - to_integer_units(Decimal(expected))),
                    UNIT_TOLERANCE,
                )
                self.assertLessEqual(error_units, UNIT_TOLERANCE)

    def test_matches_original_money_lp_after_rescaling(self):
        money_bounds = [(0.0, float(row[3])) for row in self.rows]
        for tau in (Decimal("0"), Decimal("8"), Decimal("10.0003")):
            with self.subTest(tau=tau):
                original = solve_truncation_lp(self.A, money_bounds, tau)
                scaled = solve_truncation_lp(self.A, self.bounds, to_integer_units(tau))
                self.assertLessEqual(
                    abs((-scaled.fun / MONEY_SCALE) - (-original.fun)),
                    MONEY_TOLERANCE,
                )


if __name__ == "__main__":
    unittest.main()
