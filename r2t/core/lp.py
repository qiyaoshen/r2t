"""给定客户归属矩阵和明细贡献边界，求解单阈值截断 LP。"""

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import csr_array


# 所有查询共用的逐变量上下界类型。
Bounds = list[tuple[float, float]]


def build_single_owner_matrix(owner_ids: list[int]) -> csr_array:
    """构造每条明细只归属一个隐私实体的矩阵，适用于当前 Q3 SUM 和 COUNT。

    行按客户首次出现顺序排列，列保持明细顺序；不处理金额或计数单位。
    涉及多隐私实体归属的查询不能直接使用此函数。
    """
    owner_to_index = {owner: index for index, owner in enumerate(dict.fromkeys(owner_ids))}
    # 直接从非零坐标构造 CSR，不能先创建稠密矩阵再转换。
    # 每列恰好一个 1，空间随明细数线性增长；客户约束和列顺序保持不变。
    # https://docs.scipy.org/doc/scipy/reference/generated/scipy.sparse.csr_array.html
    row_indices = np.fromiter((owner_to_index[owner] for owner in owner_ids), dtype=np.int32)
    columns = np.arange(len(owner_ids), dtype=np.int32)
    return csr_array(
        (np.ones(len(owner_ids)), (row_indices, columns)),
        shape=(len(owner_to_index), len(owner_ids)),
    )


def solve_truncation_lp(A_ub, bounds, tau):
    """返回 HiGHS 求解结果：-result.fun 为截断值，result.x 为各个 u_k。

    bounds 与 tau 必须使用相同单位，返回值沿用该单位；函数不执行单位换算。
    Q3 SUM 使用 0.0001 原金额单位，COUNT 使用条数。HiGHS 仍求解连续变量的浮点 LP，
    不会因输入的贡献为整数而改成整数规划。
    """
    tau = float(tau)
    if not np.isfinite(tau) or tau < 0:
        raise ValueError("tau 必须是有限的非负数")

    num_customers, num_rows = A_ub.shape

    # linprog 做最小化；负系数将目标转换为最大化保留贡献。
    result = linprog(
        c=-np.ones(num_rows),
        A_ub=A_ub,
        b_ub=np.full(num_customers, tau),
        bounds=bounds,
        method="highs",
    )

    if not result.success:
        raise RuntimeError(f"tau={tau} 的 LP 求解失败：{result.message}")

    return result
