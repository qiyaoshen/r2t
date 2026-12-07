"""补表失败与重复安装时，验证已有表不被覆盖。"""
from pathlib import Path
import unittest
from unittest.mock import MagicMock, patch

from r2t.database import q9_setup


class Q9InstallTests(unittest.TestCase):
    def test_partial_destination_is_rejected_before_writes(self):
        connection, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = [("orders",), ("part",)]
        with self.assertRaisesRegex(ValueError, "已有"):
            q9_setup._install_tables(connection, cursor, Path("."), {}, 0, "")
        cursor.execute.assert_called_once_with("SHOW TABLES")
        connection.commit.assert_not_called()

    def test_failed_load_cleans_only_its_own_tables_in_reverse_order(self):
        connection, cursor = MagicMock(), MagicMock()
        cursor.fetchall.return_value = []
        cursor.fetchone.return_value = (1,)
        with patch.object(q9_setup, "uuid4") as uuid, patch.object(
            q9_setup, "load_table", side_effect=[1, ValueError("fixture load failure")]
        ):
            uuid.return_value.hex = "test"
            with self.assertRaisesRegex(ValueError, "fixture load failure"):
                q9_setup._install_tables(connection, cursor, Path("."), {}, 0, "")
        statements = [call.args[0] for call in cursor.execute.call_args_list]
        self.assertEqual([s for s in statements if s.startswith("DROP")],
                         ["DROP TABLE IF EXISTS q9_test_part", "DROP TABLE IF EXISTS q9_test_nation"])
        self.assertFalse(any(s.startswith("RENAME") for s in statements))
        connection.rollback.assert_called_once()
        connection.commit.assert_not_called()
