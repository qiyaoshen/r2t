"""在同一份已验证的 Q9 候选上重复加噪，评估合成数据的利润误差。"""
from statistics import mean, median

import numpy as np

from r2t.queries.q9.noise import ComponentCandidates, privatize_profit


def evaluate_profit(revenue: ComponentCandidates, cost: ComponentCandidates, *,
                    true_profit_units: int, epsilon: float, beta: float,
                    num_runs: int, seed: int | None = None) -> dict:
    """保留全部轮次。金额沿用候选单位，相对误差按比例记录。"""
    if type(num_runs) is not int or num_runs <= 0:
        raise ValueError("运行次数须为正整数")

    # 首轮沿用单次命令的种子。分支 0、1 已由首轮收入和成本使用，
    # 另用分支 2 生成后续各轮的种子，增加轮数也能复现已有的前几轮。
    root_seed = int(np.random.SeedSequence(seed).entropy)
    seed_rng = np.random.default_rng(np.random.SeedSequence(root_seed, spawn_key=(2,)))
    runs = []
    errors = []
    for number in range(1, num_runs + 1):
        trial_seed = root_seed if number == 1 else int.from_bytes(seed_rng.bytes(16), "little")
        noisy = privatize_profit(revenue, cost, epsilon=epsilon, beta=beta, seed=trial_seed)
        profit = noisy.profit_units
        absolute_error = abs(profit - true_profit_units)
        # 利润和真值都可能为负。真值为零时，只能报告绝对误差。
        relative_error = None
        if true_profit_units != 0:
            relative_error = absolute_error / abs(true_profit_units)
            errors.append(relative_error)
        runs.append({
            "run": number, "revenue_units": noisy.revenue_units, "cost_units": noisy.cost_units,
            "profit_units": profit, "absolute_error_units": absolute_error,
            "relative_error": relative_error,
        })

    return {
        "epsilon": epsilon, "beta": beta, "seed": root_seed, "true_profit_units": true_profit_units,
        "runs": runs,
        "summary": {
            "num_runs": num_runs,
            "median_relative_error": median(errors) if errors else None,
            "mean_relative_error": mean(errors) if errors else None,
        },
    }
