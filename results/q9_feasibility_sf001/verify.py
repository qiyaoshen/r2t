"""Run from the project root with its Python. Uses session-local MySQL tables."""
from collections import Counter
from decimal import Decimal
from pathlib import Path
from itertools import islice
import json
import sys
import numpy as np

root = Path.cwd()
sys.path.insert(0, str(root))
from r2t.config import get_experiment_config
from r2t.database.connection import connect_database
from r2t.core.lp import build_single_owner_matrix
from r2t.core.mechanism import generate_thresholds, privatize_candidates
from r2t.experiments.runner import solve_candidates
from r2t.queries.q3.units import to_integer_units, MONEY_SCALE

config = get_experiment_config('0.01')
tables = {
    'part': ('p_partkey INT PRIMARY KEY', (0,)),
    'supplier': ('s_suppkey INT PRIMARY KEY, s_nationkey INT NOT NULL', (0, 3)),
    'partsupp': ('ps_partkey INT, ps_suppkey INT, ps_supplycost DECIMAL(15,2) NOT NULL, PRIMARY KEY(ps_partkey,ps_suppkey)', (0, 1, 3)),
    'nation': ('n_nationkey INT PRIMARY KEY', (0,)),
}
join_sql = """
FROM lineitem AS l
JOIN pilot_part AS p ON p.p_partkey=l.l_partkey
JOIN pilot_supplier AS s ON s.s_suppkey=l.l_suppkey
JOIN pilot_partsupp AS ps ON ps.ps_partkey=l.l_partkey AND ps.ps_suppkey=l.l_suppkey
JOIN orders AS o ON o.o_orderkey=l.l_orderkey
JOIN pilot_nation AS n ON n.n_nationkey=s.s_nationkey
"""
revenue = 'l.l_extendedprice * (1 - l.l_discount)'
cost = 'ps.ps_supplycost * l.l_quantity'
with connect_database(config.database) as db, db.cursor() as cur:
    for table, (schema, columns) in tables.items():
        cur.execute(f'CREATE TEMPORARY TABLE pilot_{table} ({schema})')
        with (root / 'data/sf0.01' / (table + '.tbl')).open() as stream:
            fields = (line.rstrip('\n').split('|') for line in stream)
            selected = (tuple(row[i] for i in columns) for row in fields)
            while batch := list(islice(selected, 1000)):
                placeholders = ','.join(['%s'] * len(columns))
                cur.executemany(f'INSERT INTO pilot_{table} VALUES ({placeholders})', batch)
    cur.execute('SELECT l_orderkey,l_linenumber FROM lineitem')
    source_keys = set(cur.fetchall())
    cur.execute('SELECT c_custkey FROM customer')
    customer_keys = {row[0] for row in cur.fetchall()}
    cur.execute('SELECT COUNT(*) FROM orders')
    assert cur.fetchone()[0] <= config.max_orders
    cur.execute(f'SELECT SUM(amount) FROM (SELECT {revenue} - {cost} AS amount {join_sql}) AS profit')
    sql_profit = cur.fetchone()[0]
    cur.execute(f'SELECT l.l_orderkey,l.l_linenumber,o.o_custkey,{revenue},{cost} {join_sql} ORDER BY l.l_orderkey,l.l_linenumber')
    rows = cur.fetchall()

keys = [(o, n) for o,n,*_ in rows]
assert len(keys) == len(set(keys)) and set(keys) == source_keys
assert max(Counter(row[0] for row in rows).values()) <= 7
owners = [row[2] for row in rows]
assert set(owners) <= customer_keys
totals = [sum(row[col] for row in rows) for col in (3, 4)]
assert totals[0] - totals[1] == sql_profit
matrix = build_single_owner_matrix(owners)
seed = 691009
epsilon, beta = .8, .1
streams = np.random.SeedSequence(seed).spawn(2)
details = {}
noisy = []
# DBGEN prices in cents, quantity <= 50. Use the same 0.0001 unit on both sides.
for col, (name, max_line, stream) in enumerate(zip(('revenue','cost'), (105000,50000), streams), start=3):
    weights = [to_integer_units(row[col]) for row in rows]
    assert max(weights) <= max_line * MONEY_SCALE
    by_customer = Counter()
    for owner, weight in zip(owners, weights, strict=True):
        by_customer[owner] += weight
    sensitivity = config.max_orders * 7 * max_line * MONEY_SCALE
    taus = generate_thresholds(sensitivity)
    values, seconds = solve_candidates(matrix, [(0,w) for w in weights], taus)
    # For one owner per column, the exact optimal objective has a closed form.
    reference = [sum(min(tau, total) for total in by_customer.values()) for tau in taus]
    max_error = max(abs(value - exact) for value, exact in zip(values, reference, strict=True))
    assert max_error < .01 and reference[-1] == sum(weights)
    sample = privatize_candidates(taus, values, epsilon/2, beta/2, np.random.default_rng(stream))
    noisy.append(sample / MONEY_SCALE)
    details[name] = dict(sum=str(totals[col-3]), max_line=max_line, gs_units=sensitivity,
                         candidates=len(taus), max_lp_error_units=max_error, lp_seconds=sum(seconds))
print(json.dumps(dict(scale='0.01', rows=len(rows), unique_keys=len(set(keys)),
                      customers=len(set(owners)), negative_profit_rows=sum(row[3]<row[4] for row in rows),
                      nested_sql_profit=str(sql_profit), details=details, epsilon=epsilon, beta=beta,
                      synthetic_test_seed=seed, noisy_profit_one_draw=noisy[0]-noisy[1]),indent=2))
