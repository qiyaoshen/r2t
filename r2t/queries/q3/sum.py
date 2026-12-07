"""Q3 SUM 数据读取及 LP 输入；公开范围和金额单位由独立模块负责。"""
from decimal import Decimal
from pathlib import Path
from scipy.sparse import csr_array
from r2t.database.connection import connect_database
from r2t.queries.q3.variants import query_paths
from r2t.core.lp import Bounds, build_single_owner_matrix
from r2t.queries.tpch import to_integer_units


SQL_DIR = Path(__file__).resolve().parent / "sql"
Q3Row = tuple[int, int, int, Decimal]


def load_q3_data(
    sql_dir: Path, *, database: str = "r2t_tpch", variant: str = "filtered"
) -> tuple[Decimal, list[Q3Row]]:
    """在指定数据库执行两条只读查询，返回真实收入和带客户归属的明细。

    SQL 使用未限定库名的表，实际数据库由连接参数选择，不拼接 SQL 替换库名。
    默认仍连接 SF=0.01，保持现有单规模检查脚本的行为。
    """
    scalar_path, detail_path = query_paths(sql_dir, "sum", variant)
    scalar_sql = scalar_path.read_text(encoding="utf-8")
    full_join_sql = detail_path.read_text(encoding="utf-8")

    with connect_database(database) as connection:
        with connection.cursor() as cursor:
            cursor.execute(scalar_sql)
            scalar_row = cursor.fetchone()
            cursor.execute(full_join_sql)
            raw_rows = cursor.fetchall()

    # 当前验证案例要求非空结果，空集留待单独测试。
    if not raw_rows:
        raise ValueError("Q3 没有符合条件的明细，请检查数据和查询参数")
    if scalar_row is None or not isinstance(scalar_row[0], Decimal):
        raise TypeError("Q3 的 SUM 结果应为 Decimal")

    rows: list[Q3Row] = []
    for customer_id, order_id, line_number, contribution in raw_rows:
        if not (
            isinstance(customer_id, int)
            and isinstance(order_id, int)
            and isinstance(line_number, int)
        ):
            raise TypeError("客户、订单和明细编号应为 int")
        if not isinstance(contribution, Decimal):
            raise TypeError(
                f"预期 contribution 为 Decimal，实际为 {type(contribution).__name__}"
            )
        rows.append((customer_id, order_id, line_number, contribution))
    return scalar_row[0], rows


def build_q3_lp_inputs(rows: list[Q3Row]) -> tuple[csr_array, Bounds]:
    """将原金额明细转换为归属矩阵 A 和整数金额单位的变量边界。

    A 不随单位变化；bounds[k] = (0, ψ(q_k) * MONEY_SCALE)。
    调用方必须将 tau 同样换算为整数金额单位再求解。输入 rows 不被修改。
    """
    A_ub = build_single_owner_matrix([row[0] for row in rows])
    # 保留精确整数上界，数值求解时才由 SciPy 转成浮点；u_k 仍连续。
    bounds: Bounds = [(0, to_integer_units(row[3])) for row in rows]
    return A_ub, bounds
