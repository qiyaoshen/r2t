"""Q3 的敏感度、答案上界和 SQL 数据域核验。"""
from decimal import Decimal

from r2t.database.connection import connect_database
from r2t.queries.tpch import (
    TPCHPublicBounds as Q3PublicBounds,
    bounds_for_dataset as bounds_for_dataset,
    revenue_upper_bound_units,
    to_integer_units,
)


DEFAULT_Q3_BOUNDS = Q3PublicBounds()


def q3_sensitivity_bound(bounds: Q3PublicBounds = DEFAULT_Q3_BOUNDS) -> int:
    """增删一位客户及其关联明细，最多影响该数据域所允许的总收入。"""
    return revenue_upper_bound_units(bounds)


def q3_answer_upper_bound(bounds: Q3PublicBounds = DEFAULT_Q3_BOUNDS) -> int:
    """Q3 SUM 公开裁剪所用的答案上限。主外键连接和筛选使每条明细至多计入一次。"""
    return revenue_upper_bound_units(bounds)


def validate_q3_domain_stats(
    *,
    order_count: int,
    max_lines_per_order: int,
    min_contribution: Decimal | None,
    max_contribution: Decimal | None,
    orphan_order_count: int,
    orphan_lineitem_count: int,
    bounds: Q3PublicBounds = DEFAULT_Q3_BOUNDS,
) -> None:
    """只检查统计量是否符合固定范围；不返回上界，不修改配置。

    本函数及异常仅用于内部实验诊断，不是差分隐私输出接口。
    空明细表属于合法数据域（即使目前的 Q3 LP 检查脚本要求非空）。
    """
    if not 0 <= order_count <= bounds.max_orders:
        raise ValueError("订单数超出公开范围")
    if not 0 <= max_lines_per_order <= bounds.max_lines_per_order:
        raise ValueError("每笔订单的明细数超出公开范围")
    if orphan_order_count != 0 or orphan_lineitem_count != 0:
        raise ValueError("存在无法关联客户或订单的记录")

    if min_contribution is None and max_contribution is None:
        if max_lines_per_order != 0:
            raise ValueError("明细统计量不一致")
        return
    if min_contribution is None or max_contribution is None:
        raise ValueError("明细贡献统计量不完整")

    min_units = to_integer_units(min_contribution)
    max_units = to_integer_units(max_contribution)
    if not min_units <= max_units <= to_integer_units(bounds.max_line_contribution):
        raise ValueError("明细贡献超出公开范围")


def check_q3_domain(
    bounds: Q3PublicBounds = DEFAULT_Q3_BOUNDS, *, database: str = "r2t_tpch"
) -> None:
    """只读检查整个实验库是否符合声明范围；不是私有答案发布步骤。

    前提是采用 r2t/database/schema.sql 的主键、非空和 DECIMAL 定义。
    检查所有明细而非只检查 Q3 筛选后的明细；同一 SQL 读取一致快照。
    检查不约束或修改真实数据，也不会自动抬高公开上界。
    多规模入口应从同一 ExperimentConfig 取得 database 和 bounds；默认值兼容旧脚本。
    """
    sql = """
    SELECT
        (SELECT COUNT(*) FROM orders) AS order_count,
        (SELECT COALESCE(MAX(line_count), 0)
         FROM (SELECT COUNT(*) AS line_count FROM lineitem GROUP BY l_orderkey)
         AS counts_by_order) AS max_lines_per_order,
        (SELECT MIN(l_extendedprice * (1 - l_discount)) FROM lineitem)
            AS min_contribution,
        (SELECT MAX(l_extendedprice * (1 - l_discount)) FROM lineitem)
            AS max_contribution,
        (SELECT COUNT(*) FROM orders AS o
         LEFT JOIN customer AS c ON c.c_custkey = o.o_custkey
         WHERE c.c_custkey IS NULL) AS orphan_order_count,
        (SELECT COUNT(*) FROM lineitem AS l
         LEFT JOIN orders AS o ON o.o_orderkey = l.l_orderkey
         WHERE o.o_orderkey IS NULL) AS orphan_lineitem_count
    """
    with connect_database(database) as connection:
        with connection.cursor(dictionary=True) as cursor:
            cursor.execute(sql)
            stats = cursor.fetchone()
    if stats is None:
        raise RuntimeError("未取得数据范围检查结果")
    validate_q3_domain_stats(**stats, bounds=bounds)
