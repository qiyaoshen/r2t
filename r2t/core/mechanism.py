"""R2T 外层机制：公开候选阈值生成、候选加噪和下移、最终取最大值。

阈值与全局敏感度上界必须使用同一整数单位。
数据库读取和 LP 求解由调用方负责，本模块不接收真实查询答案。
"""

from collections.abc import Sequence
from math import isfinite, log
from numbers import Real

from numpy.random import Generator


def generate_thresholds(global_sensitivity: int) -> tuple[int, ...]:
    """从 2 开始倍增，直到覆盖预先给定的正整数敏感度上界。

    上界必须对整个允许的数据库范围有效，不能从当前私有数据的
    最大客户贡献估计。函数只检查参数格式，无法验证上界的来源。

    非 2 的幂向上取整到下一个 2 的幂；上界为 1 时仍使用单个阈值 2。
    GS=0 的常量查询不走这个正敏感度分支，后续单独处理。
    """
    if isinstance(global_sensitivity, bool) or not isinstance(global_sensitivity, int):
        raise TypeError("global_sensitivity 必须是整数")
    if global_sensitivity <= 0:
        raise ValueError("global_sensitivity 必须大于 0")

    # 整数运算计算 ceil(log2(GS))，避免浮点 log 在 2 的幂附近舍入。
    num_candidates = max(1, (global_sensitivity - 1).bit_length())
    return tuple(2 ** j for j in range(1, num_candidates + 1))


def privatize_candidate(
    truncated_value: float,
    tau_units: int,
    num_candidates: int,
    epsilon: float,
    beta: float,
    rng: Generator,
) -> float:
    """按论文 Section 5 公式 (7)，计算一个候选的带噪、下移答案。

    truncated_value 是 LP 的截断答案，和 tau_units 使用同一整数金额单位。
    epsilon 是完整一轮 R2T 的总预算；num_candidates 是公开候选的总数，
    不是当前候选的序号。beta 控制准确性保证的失败概率，不是隐私预算。
    https://www.cse.ust.hk/~yike/R2T.pdf

    rng 由调用方传入；固定种子仅用于测试，不应作为私有结果发布的配置。
    返回值仍使用输入的金额单位，但允许小数和负数，不取整或截为零。
    与零取最大值由后续汇总步骤执行。本函数用于论文实验复现。
    """
    for name, value in (("tau_units", tau_units), ("num_candidates", num_candidates)):
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"{name} 必须是整数")
        if value <= 0:
            raise ValueError(f"{name} 必须大于 0")

    for name, value in (("truncated_value", truncated_value), ("epsilon", epsilon), ("beta", beta)):
        if isinstance(value, bool) or not isinstance(value, Real):
            raise TypeError(f"{name} 必须是实数")
        if not isfinite(value):
            raise ValueError(f"{name} 必须是有限数值")
    if truncated_value < 0:
        raise ValueError("truncated_value 不能为负数")
    if epsilon <= 0:
        raise ValueError("epsilon 必须大于 0")
    if not 0 < beta < 1:
        raise ValueError("beta 必须在 (0, 1) 内")

    # 每个候选分配 epsilon / m，因此 Laplace 尺度为 tau / (epsilon / m)。
    # 这里已是整数金额单位，不能再次乘 MONEY_SCALE；log 为自然对数。
    scale = num_candidates * tau_units / epsilon
    shift = scale * log(num_candidates / beta)
    if not isfinite(scale) or scale <= 0 or not isfinite(shift):
        raise ValueError("参数导致噪声尺度或下移量超出浮点计算范围")

    noise = rng.laplace(loc=0.0, scale=scale)
    candidate = float(truncated_value + noise - shift)
    if not isfinite(candidate):
        raise ValueError("带噪候选超出浮点计算范围")
    return candidate


def privatize_candidates(
    thresholds: Sequence[int],
    truncated_values: Sequence[float],
    epsilon: float,
    beta: float,
    rng: Generator,
) -> float:
    """按论文 Section 5 公式 (7)、(8)，返回一轮 R2T 的最终答案。

    来源：https://www.cse.ust.hk/~yike/R2T.pdf，第 5 页。
    thresholds 必须是从公开上界生成的完整候选，truncated_values 与其
    逐项对应且使用相同单位；调用方不能按私有数据筛选或提前删去候选。
    每项沿用相同的总预算 epsilon，并由单候选函数按总数 m 分配。

    公式 (8) 的基准是 Q(I, 0)。本函数适用于当前非负贡献 LP，
    其 Q(I, 0)=0，因此从零开始取最大值。函数只返回最终标量，
    不使用真实答案来选择候选；结果仍是整数金额单位下的浮点值。
    """
    num_candidates = len(thresholds)
    if num_candidates == 0:
        raise ValueError("候选阈值不能为空")
    if len(truncated_values) != num_candidates:
        raise ValueError("阈值与截断答案数量必须一致")

    answer = 0.0
    for tau_units, truncated_value in zip(thresholds, truncated_values, strict=True):
        # 同一个生成器持续抽取新噪声，不能在循环内用固定种子重新初始化。
        candidate = privatize_candidate(
            truncated_value=truncated_value,
            tau_units=tau_units,
            num_candidates=num_candidates,
            epsilon=epsilon,
            beta=beta,
            rng=rng,
        )
        answer = max(answer, candidate)
    return answer


def clip_to_public_range(answer: float, upper_bound: int) -> float:
    """将最终输出裁剪到公开区间 [0, upper_bound]，输入须使用同一单位。

    这是本项目的可选后处理对照，不属于论文公式 (7)、(8) 的原始计算。
    依据 DP 的后处理性质（论文 Section 5 也使用此性质），不额外消耗预算。
    调用方须证明真实答案位于该公开区间；不能使用真实答案或当前数据的
    最大值作为上限。本函数不接收真实答案、不抽噪声、不修改候选范围。
    https://www.cse.ust.hk/~yike/R2T.pdf
    """
    if isinstance(answer, bool) or not isinstance(answer, Real):
        raise TypeError("answer 必须是实数")
    if not isfinite(answer):
        raise ValueError("answer 必须是有限数值")
    if isinstance(upper_bound, bool) or not isinstance(upper_bound, int):
        raise TypeError("upper_bound 必须是整数金额单位的整数")
    if upper_bound < 0:
        raise ValueError("upper_bound 不能为负数")
    # 当前实验上限小于 2**53，浮点可以精确表示。更大的范围须另行处理精度。
    if upper_bound > 2 ** 53:
        raise ValueError("upper_bound 超出当前实现可精确表示的整数范围")
    return float(min(max(answer, 0.0), upper_bound))
