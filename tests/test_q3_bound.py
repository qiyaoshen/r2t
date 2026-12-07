"""测试公开上界与内部范围校验，所有数据均为合成统计量。"""

from dataclasses import FrozenInstanceError
from decimal import Decimal
import unittest
from unittest.mock import create_autospec, patch

from mysql import connector

from r2t.queries.q3.domain import DEFAULT_Q3_BOUNDS, Q3PublicBounds, q3_sensitivity_bound, validate_q3_domain_stats
from r2t.core.mechanism import generate_thresholds


class Q3BoundTests(unittest.TestCase):
    def setUp(self):
        self.stats = dict(
            order_count=15000, max_lines_per_order=7,
            min_contribution=Decimal("0"), max_contribution=Decimal("105000"),
            orphan_order_count=0, orphan_lineitem_count=0,
        )

    def test_default_bound_and_candidate_coverage(self):
        # 读取已存在的重新导出函数，再临时替换，避免字符串属性引用的解析歧义。
        connect = create_autospec(
            vars(connector)["connect"], side_effect=AssertionError("不得读取数据")
        )
        with patch.dict(vars(connector), {"connect": connect}):
            bound = q3_sensitivity_bound()
        self.assertEqual(bound, 110250000000000)
        thresholds = generate_thresholds(bound)
        self.assertEqual(len(thresholds), 47)
        self.assertLess(thresholds[-2], bound)
        self.assertEqual(thresholds[-1], 2 ** 47)

    def test_explicit_alternative_public_configuration(self):
        bounds = Q3PublicBounds(2, 3, Decimal("0.0001"))
        self.assertEqual(q3_sensitivity_bound(bounds), 6)

    def test_exact_limits_are_accepted(self):
        validate_q3_domain_stats(**self.stats)

    def test_smaller_and_empty_instances_are_accepted(self):
        validate_q3_domain_stats(**(self.stats | {"order_count": 100}))
        validate_q3_domain_stats(**(self.stats | {
            "order_count": 0, "max_lines_per_order": 0,
            "min_contribution": None, "max_contribution": None,
        }))

    def test_exceeding_each_limit_and_orphans_are_rejected(self):
        violations = (
            {"order_count": 15001},
            {"max_lines_per_order": 8},
            {"min_contribution": Decimal("-0.0001")},
            {"max_contribution": Decimal("105000.0001")},
            {"orphan_order_count": 1},
            {"orphan_lineitem_count": 1},
        )
        for violation in violations:
            with self.subTest(violation=violation):
                with self.assertRaises(ValueError):
                    validate_q3_domain_stats(**(self.stats | violation))
                self.assertEqual(q3_sensitivity_bound(), 110250000000000)

    def test_incomplete_contribution_statistics_are_rejected(self):
        with self.assertRaises(ValueError):
            validate_q3_domain_stats(**(self.stats | {"min_contribution": None}))

    def test_invalid_public_parameters_are_rejected(self):
        for kwargs in (
            {"max_orders": 0}, {"max_orders": True},
            {"max_lines_per_order": -1}, {"max_lines_per_order": 7.0},
            {"max_line_contribution": Decimal("0")},
            {"max_line_contribution": Decimal("0.00001")},
        ):
            with self.subTest(kwargs=kwargs):
                with self.assertRaises(ValueError):
                    Q3PublicBounds(**kwargs)

    def test_public_configuration_is_immutable(self):
        # 故意尝试改动冻结对象，验证保护生效，而非业务代码中的普通赋值。
        with self.assertRaises(FrozenInstanceError):
            setattr(DEFAULT_Q3_BOUNDS, "max_orders", 20000)


if __name__ == "__main__":
    unittest.main()
