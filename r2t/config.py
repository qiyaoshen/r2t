"""将公开实验规模、数据库和数据域上界绑定，避免跨规模混用。

数据库名由项目建库步骤确定；订单容量按 DBGEN 的 SF=1 基准 1500000
乘以预先指定的 SF 得到。配置不读取数据库，也不按实际统计量自动扩容。
"""

from dataclasses import dataclass
from types import MappingProxyType



@dataclass(frozen=True)
class ExperimentConfig:
    scale_factor: str
    database: str
    max_orders: int


# 字符串表示公开规模，避免浮点数作为配置键。默认继续使用旧实验，兼容原入口。
DEFAULT_SCALE = "0.01"
EXPERIMENTS = MappingProxyType({
    "0.01": ExperimentConfig("0.01", "r2t_tpch", 15000),
    "0.125": ExperimentConfig(
        "0.125", "r2t_tpch_sf0125", 187500
    ),
    # SF=0.25 的公开订单容量：1500000 × 0.25，不由实测客户贡献反推。
    "0.25": ExperimentConfig(
        "0.25", "r2t_tpch_sf025", 375000
    ),
})


def get_experiment_config(scale_factor: str = DEFAULT_SCALE) -> ExperimentConfig:
    """只允许预先声明的实验配置，不接受按运行结果临时推导的范围。"""
    try:
        return EXPERIMENTS[scale_factor]
    except KeyError:
        raise ValueError(f"不支持的实验规模：{scale_factor}；可选 {tuple(EXPERIMENTS)}") from None
