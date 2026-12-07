"""补齐 Q9 的四张维表，并将六表连接的结果与 DBGEN 原始文件逐客户核对。"""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from hashlib import file_digest
from pathlib import Path
import re
from uuid import uuid4

from r2t.config import ExperimentConfig
from r2t.database.connection import connect_database
from r2t.database.loader import iter_tbl_batches, load_table
from r2t.paths import PROJECT_ROOT


TABLES = ("nation", "part", "supplier", "partsupp")
SCHEMA = Path(__file__).with_name("q9_schema.sql")
PROFIT_SQL = PROJECT_ROOT / "r2t" / "queries" / "q9" / "sql" / "q9_profit.sql"
BATCH_SIZE = 1000

# 核验时另连 customer 表，以独立确认订单的客户归属。
REFERENCE_JOIN = """
FROM orders AS o
JOIN lineitem AS l ON l.l_orderkey=o.o_orderkey
JOIN partsupp AS ps ON ps.ps_partkey=l.l_partkey AND ps.ps_suppkey=l.l_suppkey
JOIN supplier AS s ON s.s_suppkey=ps.ps_suppkey
JOIN nation AS n ON n.n_nationkey=s.s_nationkey
JOIN part AS p ON p.p_partkey=ps.ps_partkey
JOIN customer AS c ON c.c_custkey=o.o_custkey
"""


@dataclass
class _CustomerTotals:
    lines: int = 0
    revenue: Decimal = Decimal(0)
    cost: Decimal = Decimal(0)


def _file_reference(data_dir: Path):
    def records(table: str, columns: int):
        for batch in iter_tbl_batches(data_dir / f"{table}.tbl", columns, BATCH_SIZE):
            yield from batch

    unit_cost = {(r[0], r[1]): Decimal(r[3]) for r in records("partsupp", 5)}
    owners = {r[0]: int(r[1]) for r in records("orders", 9)}
    customers = {int(r[0]) for r in records("customer", 8)}
    totals = defaultdict(_CustomerTotals)
    losses = 0
    for line in records("lineitem", 16):
        owner = owners[line[0]]
        if owner not in customers:
            raise ValueError(f"订单 {line[0]} 的客户不在 customer.tbl 中")
        revenue = Decimal(line[5]) * (1 - Decimal(line[6]))
        cost = Decimal(line[4]) * unit_cost[line[1], line[2]]
        customer = totals[owner]
        customer.lines += 1
        customer.revenue += revenue
        customer.cost += cost
        losses += revenue < cost
    return totals, losses


def _with_prefix(statement: str, prefix: str) -> str:
    # 替换完整表名，所有 JOIN 列及基础三表继续指向原位置。
    return re.sub(r"\b(nation|part|supplier|partsupp)\b", lambda m: prefix + m[0], statement)


def _check_tables(cursor, reference, losses: int, profit_sql: str, prefix: str = "") -> dict:
    cursor.execute(_with_prefix(profit_sql, prefix))
    profit, = cursor.fetchone()
    joins = _with_prefix(REFERENCE_JOIN, prefix)
    cursor.execute("SELECT COUNT(*), COUNT(DISTINCT l.l_orderkey,l.l_linenumber) " + joins)
    joined, distinct_keys = cursor.fetchone()
    cursor.execute("SELECT COUNT(*) FROM lineitem")
    source_count, = cursor.fetchone()
    if not joined == distinct_keys == source_count:
        raise ValueError(f"lineitem={source_count}, join={joined}, unique keys={distinct_keys}")
    cursor.execute("SELECT o.o_custkey, COUNT(*), SUM(l.l_extendedprice*(1-l.l_discount)), "
                   "SUM(ps.ps_supplycost*l.l_quantity) " + joins + " GROUP BY o.o_custkey")
    per_owner = {owner: _CustomerTotals(count, rev, cost) for owner, count, rev, cost in cursor}
    if per_owner != reference:
        raise ValueError("SQL 与原始文件的逐客户明细数或金额不一致")
    revenue = sum((v.revenue for v in reference.values()), Decimal(0))
    cost = sum((v.cost for v in reference.values()), Decimal(0))
    if profit != revenue - cost:
        raise ValueError("SQL 标量利润与原始收入减成本不一致")
    counts = {}
    for table in TABLES:
        cursor.execute(f"SELECT COUNT(*) FROM {prefix}{table}")
        counts[table], = cursor.fetchone()
    return dict(added_table_counts=counts, source_lines=source_count, joined_rows=joined,
                unique_line_keys=distinct_keys, verified_customers=len(reference),
                negative_profit_lines=losses, revenue=str(revenue), cost=str(cost),
                nested_profit=str(profit), difference=str(profit - (revenue - cost)))


def _install_tables(connection, cursor, data_dir: Path, reference, losses: int, profit_sql: str) -> None:
    cursor.execute("SHOW TABLES")
    if set(TABLES).intersection(name for name, in cursor.fetchall()):
        raise ValueError("目标库已有 Q9 补充表，请使用默认只读核验")
    prefix = f"q9_{uuid4().hex}_"
    definitions = [s.strip() for s in SCHEMA.read_text(encoding="utf-8").split(";") if s.strip()]
    created = []
    try:
        for table, ddl in zip(TABLES, definitions, strict=True):
            if not re.match(rf"CREATE\s+TABLE\s+{table}\s*\(", ddl, re.IGNORECASE):
                raise ValueError(f"Q9 DDL 中预期的表为 {table}")
            cursor.execute(_with_prefix(ddl, prefix))
            staging = prefix + table
            created.append(staging)
            inserted = load_table(cursor, staging, data_dir / f"{table}.tbl", BATCH_SIZE)
            cursor.execute(f"SELECT COUNT(*) FROM {staging}")
            if cursor.fetchone()[0] != inserted:
                raise ValueError(f"{table} 文件行数与已插入行数不一致")
        _check_tables(cursor, reference, losses, profit_sql, prefix)
        connection.commit()
        # 一条 RENAME 发布四表；另一个安装进程若已占用目标名，该语句整体失败。
        renames = ", ".join(f"{prefix}{table} TO {table}" for table in TABLES)
        cursor.execute("RENAME TABLE " + renames)
    except Exception:
        connection.rollback()
        # MySQL 建表隐式提交，按外键依赖倒序清理本次成功创建的暂存表。
        for staging in reversed(created):
            cursor.execute(f"DROP TABLE IF EXISTS {staging}")
        raise


def prepare_q9_data(config: ExperimentConfig, data_dir: Path, *, install: bool = False) -> dict:
    """默认只读；显式安装时先在暂存表核验，再发布并从正式表复核。"""
    profit_sql = PROFIT_SQL.read_text(encoding="utf-8")
    hashes = {}
    for table in (*TABLES, "customer", "orders", "lineitem"):
        with (data_dir / f"{table}.tbl").open("rb") as file:
            hashes[table] = file_digest(file, "sha256").hexdigest()
    reference, losses = _file_reference(data_dir)
    with connect_database(config.database, raise_on_warnings=True) as db, db.cursor() as cursor:
        if install:
            _install_tables(db, cursor, data_dir, reference, losses, profit_sql)
        result = _check_tables(cursor, reference, losses, profit_sql)
    return {"database": config.database, "scale": config.scale_factor, **result, "tbl_sha256": hashes}
