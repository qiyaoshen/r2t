"""验证 Q3 金额单位换算的精确性与输入限制，不连接数据库。"""

import unittest
from decimal import Decimal, localcontext

from r2t.queries.q3.units import to_integer_units


class MoneyUnitTests(unittest.TestCase):
    def test_exact_conversions(self):
        cases = {
            "0": 0,
            "0.0001": 1,
            "32702.6282": 327026282,
            "12364206.8366": 123642068366,
        }
        for amount, expected in cases.items():
            with self.subTest(amount=amount):
                self.assertEqual(to_integer_units(Decimal(amount)), expected)

    def test_trailing_zeros_do_not_lose_value(self):
        self.assertEqual(to_integer_units(Decimal("1.23000")), 12300)

    def test_extra_precision_is_rejected_without_truncation(self):
        for amount in ("0.00001", "1.23451"):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    to_integer_units(Decimal(amount))

    def test_negative_amount_is_rejected(self):
        with self.assertRaises(ValueError):
            to_integer_units(Decimal("-0.0001"))

    def test_nonfinite_amount_is_rejected(self):
        for amount in ("NaN", "sNaN", "Infinity", "-Infinity"):
            with self.subTest(amount=amount):
                with self.assertRaises(ValueError):
                    to_integer_units(Decimal(amount))

    def test_nondecimal_input_is_rejected(self):
        for amount in (1.23, 1, "1.23", None):
            with self.subTest(amount=amount):
                with self.assertRaises(TypeError):
                    to_integer_units(amount)

    def test_conversion_is_independent_of_decimal_context_precision(self):
        # 即使调用方设置较低的运算精度，已有 Decimal 的数值仍必须完整保留。
        with localcontext() as context:
            context.prec = 6
            self.assertEqual(
                to_integer_units(Decimal("12364206.8366")),
                123642068366,
            )


if __name__ == "__main__":
    unittest.main()
