"""Q3、Q9 共用的 TPC-H 金额单位和每条明细只归属一位客户时的公开容量。"""
from dataclasses import dataclass
from decimal import Decimal

from r2t.config import ExperimentConfig, get_experiment_config


# 价格和折扣各保留两位小数，因此收入需要四位；成本也用同一单位。
MONEY_SCALE = 10000


def to_integer_units(amount: Decimal) -> int:
    """把非负贡献精确换算成 0.0001 单位，例如 Decimal("1.23000") 得到 12300。

    这样 LP 边界和加噪阈值使用同一单位。LP 的保留金额仍是连续变量。
    """
    if not isinstance(amount, Decimal):
        raise TypeError("amount 必须是 Decimal，不能先经过 float 的近似表示")
    if not amount.is_finite() or amount < 0:
        raise ValueError("amount 必须是有限的非负金额")

    # 从精确分数缩放，避免 Decimal 上下文舍入或 int() 截断多余小数。
    numerator, denominator = amount.as_integer_ratio()
    units, remainder = divmod(numerator * MONEY_SCALE, denominator)
    if remainder != 0:
        raise ValueError("amount 无法精确表示为 0.0001 金额单位的整数")
    return units


@dataclass(frozen=True)
class TPCHPublicBounds:
    """订单容量由实验规模预先声明；默认值沿用 SF=0.01。

    DBGEN 的 dss.h 给出每单最多 7 条明细、每条数量最多 50。
    build.c 的 rpb_routine 单价上限采用保守值 2100、最低折扣取 0，
    得到单条收入上限 105000。字段名也用于已保存的实验报告。
    """

    max_orders: int = get_experiment_config("0.01").max_orders
    max_lines_per_order: int = 7
    max_line_contribution: Decimal = Decimal("105000")

    def __post_init__(self) -> None:
        for name in ("max_orders", "max_lines_per_order"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError(f"{name} 必须是公开指定的正整数")
        if to_integer_units(self.max_line_contribution) <= 0:
            raise ValueError("max_line_contribution 必须是可精确换算的正金额")


def bounds_for_dataset(dataset: ExperimentConfig) -> TPCHPublicBounds:
    """使用相应规模的公开订单容量，不读取数据库。"""
    return TPCHPublicBounds(max_orders=dataset.max_orders)


def lineitem_capacity(bounds: TPCHPublicBounds) -> int:
    """返回最多可能出现的明细条数，单位为条。"""
    return bounds.max_orders * bounds.max_lines_per_order


def revenue_upper_bound_units(bounds: TPCHPublicBounds) -> int:
    """每条明细在连接中至多匹配一次时的总收入上限，单位为 0.0001。"""
    return lineitem_capacity(bounds) * to_integer_units(bounds.max_line_contribution)
