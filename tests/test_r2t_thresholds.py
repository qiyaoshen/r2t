"""候选阈值的数学边界测试，不依赖数据库或实验数据。"""

import unittest

from r2t.core.mechanism import generate_thresholds


class ThresholdTests(unittest.TestCase):
    def test_power_of_two_bound(self):
        self.assertEqual(generate_thresholds(8), (2, 4, 8))

    def test_non_power_of_two_bound_is_covered(self):
        self.assertEqual(generate_thresholds(10), (2, 4, 8, 16))

    def test_smallest_positive_bounds(self):
        self.assertEqual(generate_thresholds(1), (2,))
        self.assertEqual(generate_thresholds(2), (2,))

    def test_large_integer_just_above_power_of_two(self):
        # 浮点 log 可能丢失这个 +1，但最大阈值仍必须覆盖它。
        bound = 2 ** 60 + 1
        thresholds = generate_thresholds(bound)
        self.assertEqual(len(thresholds), 61)
        self.assertLess(thresholds[-2], bound)
        self.assertEqual(thresholds[-1], 2 ** 61)

    def test_nonpositive_bound_is_rejected(self):
        for bound in (0, -1):
            with self.subTest(bound=bound):
                with self.assertRaises(ValueError):
                    generate_thresholds(bound)

    def test_noninteger_bound_is_rejected(self):
        for bound in (True, 8.0, "8", None):
            with self.subTest(bound=bound):
                with self.assertRaises(TypeError):
                    generate_thresholds(bound)


if __name__ == "__main__":
    unittest.main()
