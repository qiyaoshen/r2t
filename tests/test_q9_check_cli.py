"""Q9 核验入口的分流、快照保护和旧命令兼容。"""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from r2t.cli.check import q9
from r2t.config import get_experiment_config
from r2t.queries.q9 import validation


class Q9CheckCliTests(unittest.TestCase):
    def setUp(self):
        self.load = self.enterContext(patch.object(q9, "iter_q9_rows", autospec=True))
        self.single = self.enterContext(patch.object(q9, "check_single_threshold", autospec=True))
        self.full = self.enterContext(patch.object(q9, "check_all_thresholds", autospec=True))
        self.rows = self.load.return_value

    def test_default_runs_single_and_closes_rows(self):
        q9.main([])
        self.load.assert_called_once_with(database=get_experiment_config("0.125").database)
        self.single.assert_called_once_with(self.rows)
        self.full.assert_not_called()
        self.rows.close.assert_called_once_with()

    def test_legacy_entry_runs_all_and_saves_snapshot(self):
        self.full.return_value = {"components": {"revenue": {}, "cost": {}}}
        with TemporaryDirectory() as directory, redirect_stdout(StringIO()):
            output = Path(directory) / "candidates.json"
            validation.main(["--all-thresholds", "--output", str(output)])
            self.assertEqual(json.loads(output.read_text(encoding="utf-8")), self.full.return_value)
        self.full.assert_called_once_with(self.rows, get_experiment_config("0.125"))
        self.single.assert_not_called()
        self.rows.close.assert_called_once_with()

    def test_invalid_output_rejected_before_db_access(self):
        with TemporaryDirectory() as directory, redirect_stderr(StringIO()):
            output = Path(directory) / "candidates.json"
            with self.assertRaises(SystemExit):
                q9.main(["--output", str(output)])
            self.assertFalse(output.exists())
            output.write_text("existing snapshot", encoding="utf-8")
            with self.assertRaises(SystemExit):
                q9.main(["--all-thresholds", "--output", str(output)])
            self.assertEqual(output.read_text(encoding="utf-8"), "existing snapshot")
        self.load.assert_not_called()

    def test_failed_check_closes_rows_before_any_write(self):
        self.full.side_effect = ValueError("fixture failure")
        with TemporaryDirectory() as directory:
            output = Path(directory) / "candidates.json"
            with self.assertRaisesRegex(ValueError, "fixture failure"):
                q9.main(["--all-thresholds", "--output", str(output)])
            self.assertFalse(output.exists())
        self.rows.close.assert_called_once_with()
