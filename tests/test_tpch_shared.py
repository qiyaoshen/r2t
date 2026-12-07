"""核对 Q3 与 Q9 在同一公开容量下的收入上界和各自的输出单位。"""
from decimal import Decimal
import unittest

from r2t.config import get_experiment_config
from r2t.queries import tpch
from r2t.queries.q3 import domain as q3_domain
from r2t.queries.q3 import units as q3_units
from r2t.queries.q3.count import q3_count_sensitivity_bound
from r2t.queries.q9.domain import q9_sensitivity_bounds


class SharedTpchTests(unittest.TestCase):
    def test_q3_and_q9_public_bounds_at_each_scale(self):
        # 明细条数、收入整数单位、成本整数单位三者独立核对。
        cases = (
            ("0.01", 105_000, 110_250_000_000_000, 52_500_000_000_000),
            ("0.125", 1_312_500, 1_378_125_000_000_000, 656_250_000_000_000),
            ("0.25", 2_625_000, 2_756_250_000_000_000, 1_312_500_000_000_000),
        )
        for scale, max_count, max_revenue, max_cost in cases:
            with self.subTest(scale=scale):
                config = get_experiment_config(scale)
                bounds = tpch.bounds_for_dataset(config)
                q9 = q9_sensitivity_bounds(config)
                self.assertEqual(tpch.revenue_upper_bound_units(bounds), max_revenue)
                self.assertEqual(q3_domain.q3_sensitivity_bound(bounds), q9.revenue_units)
                self.assertEqual(q9.revenue_units, max_revenue)
                self.assertEqual(q9.cost_units, max_cost)
                self.assertEqual(q3_count_sensitivity_bound(bounds), max_count)

    def test_custom_capacity_through_shared_and_legacy_api(self):
        # 2 笔订单 × 3 条明细 × 1.2345 元；COUNT 始终使用条数。
        bounds = tpch.TPCHPublicBounds(2, 3, Decimal("1.2345"))
        legacy = q3_domain.Q3PublicBounds(2, 3, Decimal("1.2345"))
        self.assertEqual(tpch.revenue_upper_bound_units(bounds), 74_070)
        self.assertEqual(q3_domain.q3_answer_upper_bound(legacy), 74_070)
        self.assertEqual(q3_count_sensitivity_bound(legacy), 6)
        self.assertEqual(tpch.MONEY_SCALE, q3_units.MONEY_SCALE)
        self.assertEqual(tpch.to_integer_units(Decimal("1.2345")), 12_345)
        self.assertEqual(q3_units.to_integer_units(Decimal("1.2345")), 12_345)
