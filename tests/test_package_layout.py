"""目录迁移后的入口分流、资源路径和无副作用导入回归。"""
from contextlib import redirect_stdout, redirect_stderr
from decimal import Decimal
import io
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from textwrap import dedent
import unittest
from unittest.mock import create_autospec, patch

import r2t.cli.check.q3 as entry
from r2t.config import get_experiment_config
from r2t.database.loader import SCHEMA_PATH, read_table_definitions
from r2t.paths import PROJECT_ROOT, RESULTS_DIR
from r2t.queries.q3.sum import SQL_DIR
from r2t.queries.q3.variants import query_paths


class PackageTests(unittest.TestCase):
    def test_check_routes_modes_aggregation_and_variant(self):
        for variant in ("filtered", "unfiltered"):
            for aggregation, mode, handler in (
                ("sum", "candidates", "check_sum_thresholds"),
                ("count", "candidates", "check_count_thresholds"),
                ("sum", "manual", "check_sum_manual"),
            ):
                truth = Decimal("1") if aggregation == "sum" else 1
                rows = [(1, 1, 1, Decimal("1"))] if aggregation == "sum" else [(1, 1, 1)]
                loader_name = "load_q3_data" if aggregation == "sum" else "load_q3_count_data"
                loader = create_autospec(vars(entry)[loader_name], return_value=(truth, rows))
                domain = create_autospec(entry.check_q3_domain)
                mocks = {name: create_autospec(vars(entry)[name]) for name in (
                    "check_sum_thresholds", "check_count_thresholds", "check_sum_manual"
                )}
                with patch.dict(vars(entry), {**mocks, loader_name: loader, "check_q3_domain": domain}), redirect_stdout(io.StringIO()):
                    entry.main(["--scale", "0.125", "--aggregation", aggregation, "--variant", variant, "--mode", mode])
                loader.assert_called_once_with(SQL_DIR, database=get_experiment_config("0.125").database, variant=variant)
                domain.assert_called_once()
                mocks[handler].assert_called_once()
                args = mocks[handler].call_args.args
                self.assertEqual(args[:2], (rows, truth))
                if mode == "candidates":
                    self.assertEqual(len(args[2]), 51 if aggregation == "sum" else 21)
                for name, mock in mocks.items():
                    if name != handler:
                        mock.assert_not_called()

    def test_manual_count_rejected_before_database_access(self):
        check = create_autospec(entry.check_q3_domain)
        with patch.dict(vars(entry), {"check_q3_domain": check}), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as raised:
            entry.main(["--aggregation", "count", "--mode", "manual"])
        self.assertEqual(raised.exception.code, 2)
        check.assert_not_called()

    def test_resource_paths_independent_of_working_directory(self):
        original = Path.cwd()
        with TemporaryDirectory() as directory:
            try:
                os.chdir(directory)
                self.assertEqual(RESULTS_DIR, PROJECT_ROOT / "results")
                self.assertTrue((PROJECT_ROOT / "pyproject.toml").is_file())
                self.assertEqual(len(read_table_definitions(SCHEMA_PATH)), 3)
                for variant in ("filtered", "unfiltered"):
                    self.assertTrue(all(path.is_file() for path in query_paths(SQL_DIR, "sum", variant)))
            finally:
                os.chdir(original)

    def test_importing_all_modules_does_not_connect(self):
        # 测试套件可能已导入这些模块；在新进程里才能检查首次导入的行为。
        probe = dedent("""
            import importlib
            import pkgutil
            from unittest.mock import patch
            from mysql import connector

            with patch.object(connector, "connect", side_effect=AssertionError("导入不得连接数据库")) as connect:
                import r2t
                for module in pkgutil.walk_packages(r2t.__path__, "r2t."):
                    importlib.import_module(module.name)
                    print(module.name)
                connect.assert_not_called()
        """)
        result = subprocess.run([sys.executable, "-B", "-c", probe], cwd=PROJECT_ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

        # 预期名单直接来自源文件，能检出整个包被跳过，也会覆盖以后新增的同级模块。
        package = "r2t.queries.q9"
        q9_dir = PROJECT_ROOT / "r2t" / "queries" / "q9"
        expected = {package}
        expected.update(f"{package}.{path.stem}" for path in q9_dir.glob("*.py") if path.name != "__init__.py")
        missing = expected.difference(result.stdout.splitlines())
        self.assertFalse(missing, f"模块发现遗漏：{sorted(missing)}")


if __name__ == "__main__":
    unittest.main()
