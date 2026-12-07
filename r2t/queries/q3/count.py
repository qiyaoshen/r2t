"""Q3 COUNT 对照：同一连接和筛选条件，每条明细权重为 1，单位为条数。

不进行金额整数化。计数权重 ψ(q)=1 对应论文 Section 3.1 的 COUNT 定义；
LP 结构沿用 Section 6。https://www.cse.ust.hk/~yike/R2T.pdf
"""

from pathlib import Path

from r2t.database.connection import connect_database
from scipy.sparse import csr_array

from r2t.core.lp import Bounds, build_single_owner_matrix
from r2t.queries.q3.domain import DEFAULT_Q3_BOUNDS, Q3PublicBounds
from r2t.queries.q3.variants import query_paths
from r2t.queries.tpch import lineitem_capacity


Q3CountRow = tuple[int, int, int]  # 客户、订单、明细编号；不携带收入权重。


def q3_count_sensitivity_bound(bounds: Q3PublicBounds = DEFAULT_Q3_BOUNDS) -> int:
    """每个客户最多影响公开订单容量 × 每单明细上限条记录。

    仅使用预先声明的范围，不读取实际客户贡献；不用收入上限或 MONEY_SCALE。
    """
    return lineitem_capacity(bounds)


def load_q3_count_data(sql_dir: Path, *, database: str = "r2t_tpch", variant: str = "filtered") -> tuple[int, list[Q3CountRow]]:
    """核对 COUNT(*) 与已有明细查询，复用 SUM 的明细归属，仅忽略其收入列。

    两条查询在同一连接执行。当前实验仍要求非空；数据库在验证期间应保持不变。
    不改变既有明细 SQL，保证 SUM 和 COUNT 使用同一批明细。
    """
    scalar_path, detail_path = query_paths(sql_dir, "count", variant)
    scalar_sql = scalar_path.read_text(encoding="utf-8")
    detail_sql = detail_path.read_text(encoding="utf-8")
    with connect_database(database) as connection:
        with connection.cursor() as cursor:
            cursor.execute(scalar_sql)
            scalar = cursor.fetchone()
            cursor.execute(detail_sql)
            details = cursor.fetchall()
    if scalar is None or not isinstance(scalar[0], int):
        raise TypeError("COUNT(*) 应返回整数")
    if not details:
        raise ValueError("当前 COUNT 验证案例要求非空查询结果")
    rows: list[Q3CountRow] = []
    for customer, order, line, _revenue in details:
        if any(isinstance(value, bool) or not isinstance(value, int) for value in (customer, order, line)):
            raise TypeError("客户、订单和明细编号应为整数")
        rows.append((customer, order, line))
    if scalar[0] != len(rows):
        raise ValueError("SQL COUNT 与明细行数不一致")
    return scalar[0], rows


def build_q3_count_lp_inputs(rows: list[Q3CountRow]) -> tuple[csr_array, Bounds]:
    """每个 LP 变量表示保留的一条明细权重，范围 [0, 1]，不乘金额倍率。"""
    return build_single_owner_matrix([row[0] for row in rows]), [(0, 1) for _ in rows]
