"""稀疏表示与 SQL 版本的行为回归，不把数据相关截断代替 LP。"""
from decimal import Decimal
import unittest
from unittest.mock import create_autospec, patch

import numpy as np
from mysql import connector
from scipy.sparse import issparse

from r2t.experiments.runner import run_budget_experiments
from r2t.core.lp import build_single_owner_matrix, solve_truncation_lp
from r2t.queries.q3.sum import SQL_DIR, load_q3_data
from r2t.queries.q3.count import load_q3_count_data
from r2t.queries.q3.variants import query_paths
from r2t.core.mechanism import privatize_candidates


class SparseVariantTests(unittest.TestCase):
    def test_membership_and_dense_sparse_lp_agree(self):
        sparse = build_single_owner_matrix([8, 2, 8, 8, 2])
        dense = np.array([[1, 0, 1, 1, 0], [0, 1, 0, 0, 1]], dtype=float)
        self.assertTrue(issparse(sparse))
        np.testing.assert_array_equal(sparse.toarray(), dense)
        self.assertEqual(sparse.nnz, 5)
        for weights in ([3, 8, 5, 6, 9], [1] * 5):
            bounds = [(0, value) for value in weights]
            for tau in (0, 1, 4, 16, 100):
                with self.subTest(weights=weights, tau=tau):
                    a = solve_truncation_lp(sparse, bounds, tau)
                    b = solve_truncation_lp(dense, bounds, tau)
                    self.assertAlmostEqual(a.fun, b.fun)
                    self.assertTrue(np.all(sparse @ a.x <= tau + 1e-8))
                    self.assertTrue(np.all(a.x >= -1e-8))
                    self.assertTrue(np.all(a.x <= np.array(weights) + 1e-8))

    def test_storage_scales_with_nonzeros(self):
        matrix = build_single_owner_matrix(list(range(10000)))
        self.assertEqual(matrix.shape, (10000, 10000))
        self.assertEqual(matrix.nnz, 10000)
        self.assertLess(matrix.data.nbytes + matrix.indices.nbytes + matrix.indptr.nbytes, 250000)

    def test_unfiltered_sql_keeps_joins_removes_only_filters(self):
        for aggregation in ("sum", "count"):
            for filtered, unfiltered in zip(query_paths(SQL_DIR, aggregation, "filtered"), query_paths(SQL_DIR, aggregation, "unfiltered")):
                original, changed = filtered.read_text(), unfiltered.read_text()
                self.assertEqual(changed.strip(), original.split("WHERE ")[0].rstrip() + ";")
                self.assertIn("ON c.c_custkey = o.o_custkey", changed)
                self.assertIn("ON o.o_orderkey = l.l_orderkey", changed)
                self.assertNotIn("WHERE", changed.upper())
                self.assertNotIn("GROUP BY", changed.upper())
                self.assertNotIn("ORDER BY", changed.upper())

    def test_loaders_actually_execute_requested_version(self):
        for aggregation, loader, truth in (("sum", load_q3_data, Decimal("7")), ("count", load_q3_count_data, 1)):
            for variant in ("filtered", "unfiltered"):
                connect = create_autospec(vars(connector)["connect"])
                with self.subTest(aggregation=aggregation, variant=variant), patch.dict(vars(connector), {"connect": connect}):
                    cursor = connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
                    cursor.fetchone.return_value = (truth,)
                    cursor.fetchall.return_value = [(8, 1, 1, Decimal("7"))]
                    actual, rows = loader(SQL_DIR, database="test_db", variant=variant)
                    self.assertEqual(actual, truth)
                    self.assertEqual(len(rows), 1)
                    self.assertEqual([call.args[0] for call in cursor.execute.call_args_list], [f.read_text() for f in query_paths(SQL_DIR, aggregation, variant)])
                    self.assertEqual(connect.call_args.kwargs["database"], "test_db")

    def test_unknown_variant_is_rejected_before_database_access(self):
        with self.assertRaises(ValueError):
            query_paths(SQL_DIR, "sum", "wrong")

    def test_extracted_noise_loop_preserves_rng_sequence(self):
        thresholds, values, epsilons = (2, 4, 8), [2., 4., 5.], (0.8, 1.6)
        entropy, experiments = run_budget_experiments(thresholds, values, 5, epsilons, .1, 10, seed=123)
        self.assertEqual(entropy, 123)
        children = np.random.SeedSequence(123).spawn(2)
        for epsilon, child, actual in zip(epsilons, children, experiments):
            rng = np.random.default_rng(child)
            expected = [privatize_candidates(thresholds, values, epsilon, .1, rng) for _ in range(10)]
            self.assertEqual(actual["answers_units"], expected)
            self.assertEqual(actual["spawn_key"], list(child.spawn_key))


if __name__ == "__main__":
    unittest.main()
