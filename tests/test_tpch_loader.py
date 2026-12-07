"""验证新导入器的分批读取和数据库选择边界，不连接数据库。"""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from r2t.database.loader import SCHEMA_PATH, iter_tbl_batches, read_table_definitions, validate_database_name


class LoaderTests(unittest.TestCase):
    def test_batches_preserve_rows_and_final_partial_batch(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.tbl"
            path.write_text("1|a|\n2|b|\n3|c|\n", encoding="utf-8")
            batches = list(iter_tbl_batches(path, 2, 2))
        self.assertEqual(batches, [[("1", "a"), ("2", "b")], [("3", "c")]])

    def test_late_bad_row_is_rejected_without_reading_entire_file_first(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "sample.tbl"
            path.write_text("1|a|\n2|b\n", encoding="utf-8")
            batches = iter_tbl_batches(path, 2, 1)
            self.assertEqual(next(batches), [("1", "a")])
            with self.assertRaisesRegex(ValueError, "第 2 行"):
                next(batches)

    def test_schema_reuse_excludes_old_database_selection(self):
        definitions = read_table_definitions(SCHEMA_PATH)
        self.assertEqual(len(definitions), 3)
        self.assertTrue(all(statement.startswith("CREATE TABLE") for statement in definitions))
        self.assertIn("FOREIGN KEY", definitions[1])
        self.assertIn("FOREIGN KEY", definitions[2])

    def test_unexpected_schema_is_rejected(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "schema.sql"
            path.write_text("USE another_database;", encoding="utf-8")
            with self.assertRaises(ValueError):
                read_table_definitions(path)

    def test_database_identifiers_and_batch_size(self):
        self.assertEqual(validate_database_name("r2t_tpch_sf0125"), "r2t_tpch_sf0125")
        for name in ("", "a`b", "a; DROP DATABASE x", "a" * 65):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validate_database_name(name)
        with self.assertRaises(ValueError):
            next(iter_tbl_batches(Path("unused.tbl"), 2, 0))


if __name__ == "__main__":
    unittest.main()
