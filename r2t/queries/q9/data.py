"""读取 Q9 六表连接的明细。每条明细的收入和成本归属于同一个客户。"""

from collections.abc import Generator
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

from r2t.database.connection import connect_database


class Q9Row(NamedTuple):
    private_entity_id: int   # 订单所属客户，跨订单使用同一客户编号。
    order_key: int
    line_number: int         # 与 order_key 一起唯一标识订单明细。
    revenue: Decimal
    cost: Decimal


def iter_q9_rows(*, database: str, batch_size: int = 1000) -> Generator[Q9Row, None, None]:
    """分批读取五列，逐条返回原金额单位的明细；返回顺序由数据库决定。

    遍历结束时释放连接。只消费部分记录时，可用 contextlib.closing 包住迭代器。
    """
    if batch_size <= 0:
        raise ValueError("batch_size 必须大于零")
    query_path = Path(__file__).with_name("sql") / "q9_full_join.sql"
    query = query_path.read_text(encoding="utf-8")
    # 无缓冲游标按需读取；提前结束时允许驱动释放未读结果。
    with connect_database(database, consume_results=True) as connection:
        with connection.cursor(buffered=False) as cursor:
            cursor.execute(query)
            if cursor.column_names != ("private_entity_id", "l_orderkey", "l_linenumber", "revenue", "cost"):
                raise ValueError("Q9 明细查询的列名或顺序与 Q9Row 不一致")
            while batch := cursor.fetchmany(batch_size):
                for customer_id, order_key, line_number, revenue, cost in batch:
                    if not isinstance(revenue, Decimal) or not isinstance(cost, Decimal):
                        raise TypeError("Q9 的收入和成本应由 MySQL 以 Decimal 返回")
                    yield Q9Row(customer_id, order_key, line_number, revenue, cost)
