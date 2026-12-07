"""与查询和单位无关的 LP 可行性检查；仅用于内部验证。"""
import numpy as np


def validate_lp_feasibility(result, matrix, bounds, tau, tolerance) -> None:
    """检查求解状态、变量及约束；容差须由调用方按当前单位指定。

    不推导参考目标值：不同查询必须另外验证自己的截断答案。
    """
    assert result.success, "LP 求解未成功"
    values = np.asarray(result.x)
    assert values.shape == (len(bounds),), "LP 变量数量与边界不一致"
    assert np.all(np.isfinite(values)), "LP 变量包含非有限值"
    lower = np.array([low for low, _ in bounds])
    upper = np.array([high for _, high in bounds])
    assert np.all(values >= lower - tolerance), "变量低于下界"
    assert np.all(values <= upper + tolerance), "变量超过上界"
    assert np.all(matrix @ values <= tau + tolerance), "客户贡献超过阈值"
