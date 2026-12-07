"""修改版 Q9：分别对非负收入、成本加噪，返回两项及其有符号差值。"""
from collections.abc import Sequence
from math import isfinite
from typing import NamedTuple

import numpy as np

from r2t.core.mechanism import privatize_candidates


class ComponentCandidates(NamedTuple):
    thresholds_units: Sequence[int]
    truncated_values_units: Sequence[float]


class NoisyAmounts(NamedTuple):
    revenue_units: float
    cost_units: float

    @property
    def profit_units(self) -> float:
        return self.revenue_units - self.cost_units


def privatize_profit(revenue: ComponentCandidates, cost: ComponentCandidates, *,
                     epsilon: float, beta: float, seed: int | None = None) -> NoisyAmounts:
    """从完整候选计算一轮 Q9 带噪利润，所有金额保持 0.0001 单位。"""
    if not isfinite(epsilon) or epsilon <= 0 or not 0 < beta < 1:
        raise ValueError("总 epsilon 须为有限正数，且总 beta 须在 (0, 1) 内")

    # 两项保护同一批客户，总隐私预算按基本组合相加。beta 平分用于同时控制
    # 两个分量各自的准确性事件；beta 不参与隐私预算的计算。
    component_epsilon = epsilon / 2
    component_beta = beta / 2
    revenue_stream, cost_stream = np.random.SeedSequence(seed).spawn(2)

    def draw(component: ComponentCandidates, stream: np.random.SeedSequence) -> float:
        # 核心函数按该分量自己的候选数 m 计算尺度和下移量，再取最大值。
        return privatize_candidates(component.thresholds_units, component.truncated_values_units,
                                    component_epsilon, component_beta, np.random.default_rng(stream))

    return NoisyAmounts(draw(revenue, revenue_stream), draw(cost, cost_stream))
