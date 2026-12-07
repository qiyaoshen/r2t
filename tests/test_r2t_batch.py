"""验证完整候选的预算传递、最终选择及单候选公式的衔接。"""

import unittest
from unittest.mock import Mock, call, patch

from numpy.random import Generator

from r2t.core.mechanism import privatize_candidates


class BatchNoiseTests(unittest.TestCase):
    def setUp(self):
        self.rng = Mock(spec=Generator)

    def test_all_candidates_share_total_count_and_rng(self):
        # 最大值位于中间，确保既不是简单返回最后一项，也没有提前结束。
        with patch("r2t.core.mechanism.privatize_candidate", side_effect=[-5.0, 9.0, 2.0]) as single:
            answer = privatize_candidates((2, 4, 8), (10.0, 20.0, 30.0), 0.8, 0.1, self.rng)
        self.assertEqual(answer, 9.0)
        self.assertEqual(single.call_args_list, [
            call(truncated_value=value, tau_units=tau, num_candidates=3,
                 epsilon=0.8, beta=0.1, rng=self.rng)
            for tau, value in ((2, 10.0), (4, 20.0), (8, 30.0))
        ])

    def test_all_negative_candidates_return_zero(self):
        with patch("r2t.core.mechanism.privatize_candidate", side_effect=[-2.0, -1.0]) as single:
            answer = privatize_candidates((2, 4), (10.0, 20.0), 0.8, 0.1, self.rng)
        self.assertEqual(answer, 0.0)
        self.assertEqual(single.call_count, 2)

    def test_mismatched_lengths_are_rejected_before_sampling(self):
        for values in ((10.0,), (10.0, 20.0, 30.0)):
            with self.subTest(values=values):
                with self.assertRaises(ValueError):
                    privatize_candidates((2, 4), values, 0.8, 0.1, self.rng)
        self.rng.laplace.assert_not_called()

    def test_empty_candidates_are_rejected(self):
        with self.assertRaises(ValueError):
            privatize_candidates((), (), 0.8, 0.1, self.rng)
        self.rng.laplace.assert_not_called()

    def test_real_single_candidate_function_and_final_max(self):
        # m=2、epsilon=2、beta=0.5：尺度分别为 2、4，下移量分别为 2ln4、4ln4。
        # 指定噪声 +1、-1 后，两个候选约为 8.2274、13.4548，应选择后者。
        self.rng.laplace.side_effect = [1.0, -1.0]
        answer = privatize_candidates((2, 4), (10.0, 20.0), 2.0, 0.5, self.rng)
        self.assertAlmostEqual(answer, 13.4548225555204)
        self.assertEqual(self.rng.laplace.call_args_list, [
            call(loc=0.0, scale=2.0), call(loc=0.0, scale=4.0),
        ])


if __name__ == "__main__":
    unittest.main()
