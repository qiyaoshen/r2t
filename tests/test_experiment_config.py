"""验证数据库和公开范围配对，以及两条 Q3 查询实际使用连接指定的库。"""

from r2t.queries.q3.domain import bounds_for_dataset

from dataclasses import FrozenInstanceError
from contextlib import redirect_stdout
from decimal import Decimal
import io
import json
from operator import setitem
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import create_autospec, patch

from mysql import connector

from r2t.config import EXPERIMENTS, get_experiment_config
from r2t.queries.q3.sum import SQL_DIR, load_q3_data
from r2t.queries.q3.domain import check_q3_domain, q3_sensitivity_bound
from r2t.core.mechanism import generate_thresholds
import r2t.cli.run.evaluate_q3 as evaluation
import r2t.queries.q3.prepare as preparation
import r2t.experiments.runner as runner


class ExperimentConfigTests(unittest.TestCase):
    def test_public_configurations_and_candidate_counts(self):
        # connect 是驱动重新导出的函数。直接取得现有对象，再替换模块字典；
        # 键不存在会报错，autospec 保留签名检查，避免静默创建错误的测试目标。
        connect = create_autospec(
            vars(connector)["connect"], side_effect=AssertionError("不得读取数据")
        )
        with patch.dict(vars(connector), {"connect": connect}):
            for scale, database, orders, count in (
                ("0.01", "r2t_tpch", 15000, 47),
                ("0.125", "r2t_tpch_sf0125", 187500, 51),
                ("0.25", "r2t_tpch_sf025", 375000, 52),
            ):
                with self.subTest(scale=scale):
                    config = get_experiment_config(scale)
                    self.assertEqual(config.database, database)
                    self.assertEqual(bounds_for_dataset(config).max_orders, orders)
                    self.assertEqual(len(generate_thresholds(q3_sensitivity_bound(bounds_for_dataset(config)))), count)
        self.assertEqual(get_experiment_config().scale_factor, "0.01")

    def test_unknown_scale_and_mutation_are_rejected(self):
        with self.assertRaises(ValueError):
            get_experiment_config("1")
        # 故意尝试修改只读配置，确认运行时拒绝；并非普通业务代码中的赋值。
        with self.assertRaises(FrozenInstanceError):
            setattr(get_experiment_config(), "database", "other")
        with self.assertRaises(TypeError):
            setitem(EXPERIMENTS, "1", get_experiment_config())

    def test_query_connection_selects_each_configured_database(self):
        for config in EXPERIMENTS.values():
            # q3 查找的也是此模块命名空间；每个配置使用一个新的假连接函数。
            connect = create_autospec(vars(connector)["connect"])
            with self.subTest(scale=config.scale_factor), patch.dict(vars(connector), {"connect": connect}):
                cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
                cursor.fetchone.return_value = (Decimal("12.3456"),)
                cursor.fetchall.return_value = [(1, 2, 1, Decimal("12.3456"))]
                total, rows = load_q3_data(SQL_DIR, database=config.database)
                self.assertEqual(connect.call_args.kwargs["database"], config.database)
                self.assertEqual(total, rows[0][3])
                self.assertEqual(cursor.execute.call_count, 2)
                for call in cursor.execute.call_args_list:
                    self.assertNotIn("r2t_tpch.", call.args[0])

    def test_new_database_uses_new_bound_and_old_bound_rejects_it(self):
        config = get_experiment_config("0.125")
        connect = create_autospec(vars(connector)["connect"])
        with patch.dict(vars(connector), {"connect": connect}):
            cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
            cursor.fetchone.return_value = dict(
                order_count=187500, max_lines_per_order=7,
                min_contribution=Decimal("0"), max_contribution=Decimal("105000"),
                orphan_order_count=0, orphan_lineitem_count=0,
            )
            check_q3_domain(bounds_for_dataset(config), database=config.database)
            self.assertEqual(connect.call_args.kwargs["database"], config.database)
            with self.assertRaisesRegex(ValueError, "订单数超出"):
                check_q3_domain(bounds_for_dataset(get_experiment_config()), database=config.database)

    def test_evaluation_entry_routes_config_and_records_provenance(self):
        # 用一条合成明细走入口，只核对配置传递和记录，不评价随机结果好坏。
        config = get_experiment_config("0.125")
        check = create_autospec(check_q3_domain)
        load = create_autospec(load_q3_data, return_value=(
            Decimal("1"), [(1, 1, 1, Decimal("1"))]
        ))
        with TemporaryDirectory() as directory:
            overrides = {
                "RESULTS_DIR": Path(directory) / "results",
                "NUM_RUNS": 1,
                "EPSILONS": (0.8,),
            }
            # 在被测模块查找函数的命名空间中临时替换，退出后自动恢复。
            # 显式检查目标存在，避免 patch.dict 静默新增拼错的名称；autospec
            # 让假函数仍检查原函数签名。这些字符串是字典键，不是导入路径。
            namespace = vars(evaluation)
            self.assertTrue(overrides.keys() <= namespace.keys())
            with patch.dict(namespace, overrides), patch.dict(vars(preparation), {"check_q3_domain": check, "load_q3_data": load}), redirect_stdout(io.StringIO()):
                evaluation.main(["--scale", "0.125"])
            check.assert_called_once_with(bounds_for_dataset(config), database=config.database)
            load.assert_called_once_with(SQL_DIR, database=config.database, variant="filtered")
            files = list((Path(directory) / "results").glob("*.json"))
            self.assertEqual(len(files), 1)
            report = json.loads(files[0].read_text())
            self.assertEqual(report["database"], config.database)
            self.assertEqual(report["scale_factor"], "0.125")
            self.assertEqual(report["public_bounds"]["max_orders"], 187500)
            self.assertEqual(len(report["thresholds_units"]), 51)


if __name__ == "__main__":
    unittest.main()
