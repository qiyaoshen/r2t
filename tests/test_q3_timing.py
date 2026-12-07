"""用可控时钟区分准备、LP 和重复加噪，避免把缓存实验误记为完整运行。"""

from contextlib import redirect_stdout
from decimal import Decimal
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scipy.sparse import csr_array
import r2t.cli.run.evaluate_q3 as evaluation
import r2t.queries.q3.prepare as preparation
import r2t.experiments.runner as runner


class TimingTests(unittest.TestCase):
    def test_stage_boundaries_and_cached_lp_for_both_aggregations(self):
        for aggregation in ("sum", "count"):
            with self.subTest(aggregation=aggregation), TemporaryDirectory() as directory:
                clock = [0.0]

                def taking(seconds, result):
                    def operation(*_args, **_kwargs):
                        clock[0] += seconds
                        return result
                    return operation

                is_count = aggregation == "count"
                truth = 3 if is_count else Decimal("3")
                row = (1, 1, 1) if is_count else (1, 1, 1, Decimal("3"))
                prep_overrides = {
                    "perf_counter": lambda: clock[0],
                    "check_q3_domain": taking(2, None),
                    "load_q3_count_data" if is_count else "load_q3_data": taking(3, (truth, [row])),
                    "build_q3_count_lp_inputs" if is_count else "build_q3_lp_inputs": taking(
                        5, (csr_array([[1.0]]), [(0, 3 if is_count else 30000)])
                    ),
                }
                run_overrides = {
                    "perf_counter": lambda: clock[0],
                    "solve_truncation_lp": taking(7, SimpleNamespace(fun=-3.0)),
                    "privatize_candidates": taking(0.25, 1.25),
                }
                overrides = {"RESULTS_DIR": Path(directory) / "results", "NUM_RUNS": 2, "EPSILONS": (0.8, 1.6)}
                self.assertTrue(prep_overrides.keys() <= vars(preparation).keys())
                self.assertTrue(run_overrides.keys() <= vars(runner).keys())
                with patch.dict(vars(evaluation), overrides), patch.dict(vars(preparation), prep_overrides), patch.dict(vars(runner), run_overrides), redirect_stdout(io.StringIO()):
                    evaluation.main(["--aggregation", aggregation])
                report = json.loads(next((Path(directory) / "results").glob("*.json")).read_text())
                timing = report["timing"]
                candidates = len(report["thresholds_units"])
                self.assertEqual(timing["domain_check_seconds"], 2)
                self.assertEqual(timing["load_seconds"], 3)
                self.assertEqual(timing["build_lp_inputs_seconds"], 5)
                self.assertEqual(timing["lp_per_threshold_seconds"], [7] * candidates)
                self.assertEqual(timing["lp_total_seconds"], 7 * candidates)
                for experiment in report["experiments"]:
                    self.assertEqual(experiment["noise_batch_seconds"], 0.5)
                    self.assertEqual(experiment["noise_mean_seconds_per_run"], 0.25)
                    self.assertEqual(experiment["answers_units"], [1.25, 1.25])
                # 两组预算各两轮仅增加 1 秒，不会重新执行 SQL 或 LP。
                self.assertEqual(clock[0], 2 + 3 + 5 + 7 * candidates + 1)


if __name__ == "__main__":
    unittest.main()
