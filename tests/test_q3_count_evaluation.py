"""验证 COUNT 评估入口的数据库、单位、预算传递及报告标记。"""

from r2t.queries.q3.domain import bounds_for_dataset

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import create_autospec, patch

import r2t.cli.run.evaluate_q3 as evaluation
import r2t.queries.q3.prepare as preparation
import r2t.experiments.runner as runner
from r2t.config import get_experiment_config
from r2t.queries.q3.domain import check_q3_domain
from r2t.queries.q3.sum import load_q3_data
from r2t.queries.q3.units import to_integer_units
from r2t.queries.q3.count import load_q3_count_data
from r2t.core.mechanism import privatize_candidates


class CountEvaluationTests(unittest.TestCase):
    def test_count_entry_uses_count_units_and_keeps_fractional_noisy_output(self):
        for scale, expected_candidates in (("0.01", 17), ("0.125", 21), ("0.25", 22)):
            with self.subTest(scale=scale), TemporaryDirectory() as directory:
                config = get_experiment_config(scale)
                check = create_autospec(check_q3_domain)
                load = create_autospec(load_q3_count_data, return_value=(
                    3, [(13, 1, 1), (13, 1, 2), (99, 2, 1)]
                ))
                privatize = create_autospec(privatize_candidates, return_value=1.25)
                overrides = {
                    "RESULTS_DIR": Path(directory) / "results",
                    "NUM_RUNS": 1, "EPSILONS": (0.8,),
                }
                self.assertTrue(overrides.keys() <= vars(evaluation).keys())
                with patch.dict(vars(evaluation), overrides), patch.dict(vars(preparation), {
                    "check_q3_domain": check, "load_q3_count_data": load,
                    "load_q3_data": create_autospec(load_q3_data, side_effect=AssertionError("不能读取 SUM")),
                    "to_integer_units": create_autospec(to_integer_units, side_effect=AssertionError("COUNT 不换算金额")),
                }), patch.dict(vars(runner), {"privatize_candidates": privatize}), redirect_stdout(io.StringIO()):
                    evaluation.main(["--scale", scale, "--aggregation", "count"])
                check.assert_called_once_with(bounds_for_dataset(config), database=config.database)
                load.assert_called_once_with(preparation.SQL_DIR, database=config.database, variant="filtered")
                privatize.assert_called_once()
                thresholds, lp_values, epsilon, beta, _rng = privatize.call_args.args
                self.assertEqual(len(thresholds), expected_candidates)
                self.assertTrue(all(value == 3 for value in lp_values))
                self.assertEqual((epsilon, beta), (0.8, 0.1))
                files = list((Path(directory) / "results").glob("q3_count_*.json"))
                self.assertEqual(len(files), 1)
                report = json.loads(files[0].read_text())
                self.assertEqual(report["aggregation"], "count")
                self.assertEqual(report["value_unit"], "count")
                self.assertEqual(report["unit_scale"], 1)
                self.assertEqual(report["true_count"], 3)
                self.assertEqual(report["true_units"], 3)
                self.assertNotIn("money_scale", report)
                self.assertNotIn("true_revenue", report)
                self.assertEqual(report["experiments"][0]["answers_units"], [1.25])
                self.assertAlmostEqual(report["experiments"][0]["summary"]["mean_relative_error"], 1.75 / 3)


if __name__ == "__main__":
    unittest.main()
