"""从同一批 Q9 明细构造客户归属矩阵与收入、成本的 LP 边界。"""

from collections.abc import Iterable
from dataclasses import dataclass

from scipy.sparse import csr_array

from r2t.core.lp import Bounds, build_single_owner_matrix
from r2t.queries.tpch import to_integer_units
from r2t.queries.q9.data import Q9Row


@dataclass
class Q9LPInputs:
    matrix: csr_array
    row_customers: tuple[int, ...]
    revenue_bounds: Bounds
    cost_bounds: Bounds


def _matrix_with_labels(owner_ids: list[int]) -> tuple[csr_array, tuple[int, ...]]:
    # 核心函数按客户首次出现的顺序分配行号；行标签用于把行号还原为客户编号。
    row_customers = tuple(dict.fromkeys(owner_ids))
    return build_single_owner_matrix(owner_ids), row_customers


def build_q9_owner_matrix(rows: Iterable[Q9Row]) -> tuple[csr_array, tuple[int, ...]]:
    """返回 (归属矩阵, 各行的客户编号)。第 k 列对应本次遍历的第 k 条明细。"""
    return _matrix_with_labels([row.private_entity_id for row in rows])


def build_q9_lp_inputs(rows: Iterable[Q9Row]) -> Q9LPInputs:
    """每条明细生成一列归属和两组单变量边界。收入与成本均采用 0.0001 金额单位。"""
    owner_ids: list[int] = []
    revenue_bounds: Bounds = []
    cost_bounds: Bounds = []
    # SQL 未指定行序；三项在同一次遍历中追加，才能保证第 k 项指向同一条明细。
    for row in rows:
        owner_ids.append(row.private_entity_id)
        revenue_bounds.append((0, to_integer_units(row.revenue)))
        cost_bounds.append((0, to_integer_units(row.cost)))

    matrix, row_customers = _matrix_with_labels(owner_ids)
    return Q9LPInputs(matrix=matrix, row_customers=row_customers,
                      revenue_bounds=revenue_bounds, cost_bounds=cost_bounds)
