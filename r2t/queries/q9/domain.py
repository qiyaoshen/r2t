"""从公开数据容量推导客户级 Q9 收入和成本的敏感度上界。"""
from decimal import Decimal
from typing import NamedTuple

from r2t.config import ExperimentConfig
from r2t.queries.tpch import bounds_for_dataset, lineitem_capacity, revenue_upper_bound_units, to_integer_units


class Q9SensitivityBounds(NamedTuple):
    revenue_units: int
    cost_units: int


def q9_sensitivity_bounds(config: ExperimentConfig) -> Q9SensitivityBounds:
    """每条明细经复合键匹配一个报价，经订单归属一位客户；金额单位为 0.0001。"""
    capacity = bounds_for_dataset(config)
    # DBGEN dss.h: PS_SCST_MAX=100000 分，L_QTY_MAX=50；print.c 以原金额输出单价。
    max_line_cost = Decimal("1000.00") * 50
    return Q9SensitivityBounds(
        revenue_units=revenue_upper_bound_units(capacity),
        cost_units=lineitem_capacity(capacity) * to_integer_units(max_line_cost),
    )
