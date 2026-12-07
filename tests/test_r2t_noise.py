"""单候选公式与参数测试；不依赖数据库，不以随机误差大小判定正确性。"""

import unittest
from unittest.mock import Mock

from numpy.random import Generator, default_rng

from r2t.core.mechanism import privatize_candidate


class CandidateNoiseTests(unittest.TestCase):
    def setUp(self):
        self.rng = Mock(spec=Generator)
        self.rng.laplace.return_value = 1.25
        self.params = dict(
            truncated_value=100.0, tau_units=8, num_candidates=4,
            epsilon=2.0, beta=0.25, rng=self.rng,
        )

    def test_hand_calculated_candidate_and_noise_scale(self):
        # b=4*8/2=16；下移量=16*ln(16)=44.3614195558365。
        result = privatize_candidate(**self.params)
        self.rng.laplace.assert_called_once_with(loc=0.0, scale=16.0)
        self.assertAlmostEqual(result, 56.8885804441635)
        self.assertIsInstance(result, float)

    def test_negative_candidate_is_preserved(self):
        self.params["truncated_value"] = 0.0
        self.rng.laplace.return_value = -1.25
        self.assertAlmostEqual(privatize_candidate(**self.params), -45.6114195558365)

    def test_invalid_parameter_ranges_before_sampling(self):
        cases = {
            "truncated_value": (-1.0,), "tau_units": (0, -1),
            "num_candidates": (0, -1), "epsilon": (0.0, -1.0),
            "beta": (0.0, 1.0, -0.1, 1.1),
        }
        for name, values in cases.items():
            for value in values:
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        privatize_candidate(**(self.params | {name: value}))
        self.rng.laplace.assert_not_called()

    def test_nonfinite_inputs_are_rejected(self):
        for name in ("truncated_value", "epsilon", "beta"):
            for value in (float("nan"), float("inf"), -float("inf")):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(ValueError):
                        privatize_candidate(**(self.params | {name: value}))
        self.rng.laplace.assert_not_called()

    def test_invalid_types_are_rejected(self):
        for name in ("truncated_value", "tau_units", "num_candidates", "epsilon", "beta"):
            for value in (True, "1", None):
                with self.subTest(name=name, value=value):
                    with self.assertRaises(TypeError):
                        privatize_candidate(**(self.params | {name: value}))
        for name in ("tau_units", "num_candidates"):
            with self.subTest(name=name):
                with self.assertRaises(TypeError):
                    privatize_candidate(**(self.params | {name: 4.0}))
        self.rng.laplace.assert_not_called()

    def test_unrepresentable_scale_is_rejected_before_sampling(self):
        with self.assertRaises(ValueError):
            privatize_candidate(**(self.params | {"epsilon": 1e-320}))
        self.rng.laplace.assert_not_called()

    def test_fixed_seed_reproduces_sequence_without_resetting_each_call(self):
        # 固定种子仅用于测试。调用时复用生成器，让每个候选抽取新的噪声。
        first_rng = default_rng(2026)
        second_rng = default_rng(2026)
        first = [privatize_candidate(**(self.params | {"rng": first_rng})) for _ in range(3)]
        second = [privatize_candidate(**(self.params | {"rng": second_rng})) for _ in range(3)]
        self.assertEqual(first, second)
        self.assertGreater(len(set(first)), 1)


if __name__ == "__main__":
    unittest.main()
