"""旧 Q3 金额换算接口。当前实现由 Q3 和 Q9 共用。"""
from r2t.queries.tpch import MONEY_SCALE, to_integer_units

__all__ = ["MONEY_SCALE", "to_integer_units"]
