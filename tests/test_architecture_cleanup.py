"""验证公共可行性检查能发现错误，以及单次入口正确传递配置和单位。"""
from contextlib import redirect_stdout
import io
from types import SimpleNamespace
import unittest
from unittest.mock import create_autospec, patch

import numpy as np
from scipy.sparse import csr_array

from r2t.config import get_experiment_config
from r2t.experiments.runner import solve_candidates
from r2t.core.validation import validate_lp_feasibility
from r2t.queries.q3.prepare import prepare_q3
from r2t.core.mechanism import privatize_candidates
import r2t.cli.run.q3 as entry


class CleanupTests(unittest.TestCase):
    def test_feasibility_accepts_dense_and_sparse_with_explicit_units(self):
        for matrix in (np.array([[1., 1.]]), csr_array([[1., 1.]])):
            for scale, tolerance in ((1, 1e-6), (10000, .01)):
                result = SimpleNamespace(success=True, x=np.array([.5, .5]) * scale)
                validate_lp_feasibility(result, matrix, [(0, scale)] * 2, scale, tolerance)

    def test_feasibility_rejects_bad_status_dimensions_bounds_and_constraint(self):
        cases = [
            (False, [0., 0.]), (True, [0.]), (True, [np.nan, 0.]),
            (True, [-.1, 0.]), (True, [1.1, 0.]), (True, [.8, .8]),
        ]
        for success, values in cases:
            with self.subTest(success=success, values=values), self.assertRaises(AssertionError):
                validate_lp_feasibility(
                    SimpleNamespace(success=success, x=np.array(values)),
                    csr_array([[1., 1.]]), [(0, 1), (0, 1)], 1, 1e-6,
                )

    def test_single_entry_uses_shared_preparation_solver_and_one_noise_draw(self):
        for variant in ("filtered", "unfiltered"):
            prepared = SimpleNamespace(
                matrix=csr_array([[1.]]), bounds=[(0, 10000)], thresholds=(2, 4),
                metadata={"true_revenue": "1.0000"},
            )
            prepare = create_autospec(prepare_q3, return_value=prepared)
            solve = create_autospec(solve_candidates, return_value=([2., 4.], [.1, .1]))
            noise = create_autospec(privatize_candidates, return_value=5000.)
            with patch.dict(vars(entry), {
                "prepare_q3": prepare, "solve_candidates": solve, "privatize_candidates": noise,
            }), redirect_stdout(io.StringIO()) as output:
                entry.main(["--scale", "0.25", "--variant", variant])
            prepare.assert_called_once_with(get_experiment_config("0.25"), "sum", variant)
            solve.assert_called_once_with(prepared.matrix, prepared.bounds, prepared.thresholds)
            noise.assert_called_once()
            self.assertEqual(noise.call_args.args[:4], ((2, 4), [2., 4.], .8, .1))
            self.assertIn("R2T 答案（原金额）：0.5000", output.getvalue())
            self.assertIn("绝对误差（原金额）：0.5000", output.getvalue())


if __name__ == "__main__":
    unittest.main()
