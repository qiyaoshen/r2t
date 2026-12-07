"""Q9 单阈值和全候选核验，分别检查收入和成本。"""
from collections import defaultdict
from collections.abc import Iterable, Iterator
from decimal import Decimal

import numpy as np
from scipy.sparse import csr_array

from r2t.config import ExperimentConfig
from r2t.core.mechanism import generate_thresholds
from r2t.core.lp import Bounds, solve_truncation_lp
from r2t.core.validation import validate_lp_feasibility
from r2t.queries.tpch import MONEY_SCALE
from r2t.queries.q9.data import Q9Row
from r2t.queries.q9.domain import q9_sensitivity_bounds
from r2t.queries.q9.inputs import Q9LPInputs, build_q9_lp_inputs


TAU_UNITS = 2**33
# 沿用项目金额核验口径：0.01 个整数单位，等于 0.000001 原金额。
TOLERANCE_UNITS = 0.01


def _check_component(
    label: str,
    matrix: csr_array,
    bounds: Bounds,
    row_customers: tuple[int, ...],
    totals: dict[int, Decimal],
    tau_units: int,
) -> Decimal:
    tau = Decimal(tau_units) / MONEY_SCALE
    # 每条明细只有一位归属客户，各客户可分别保留 min(原始总额, tau)。
    capped = [min(totals[customer], tau) for customer in row_customers]
    reference = sum(capped, Decimal(0))
    clipped_customers = sum(total > tau for total in totals.values())

    result = solve_truncation_lp(matrix, bounds, tau_units)
    validate_lp_feasibility(result, matrix, bounds, tau_units, TOLERANCE_UNITS)
    # 求解器最小化保留金额的负数；翻回正号再和原金额的参考值比较。
    lp_units = Decimal.from_float(float(-result.fun))
    error_units = abs(lp_units - reference * MONEY_SCALE)
    if error_units > Decimal(str(TOLERANCE_UNITS)):
        raise AssertionError(f"{label} LP 与参考值的差为 {error_units} 个整数单位")

    # 逐客户核对实际保留金额，避免客户归属错误被相同的总和掩盖。
    expected_units = np.array([int(amount * MONEY_SCALE) for amount in capped])
    if not np.allclose(matrix @ result.x, expected_units, rtol=0, atol=TOLERANCE_UNITS):
        raise AssertionError(f"{label}存在客户的保留金额与参考值不一致")
    print(f"{label} | tau_units={tau_units} | LP={lp_units / MONEY_SCALE:.4f} | 参考={reference:.4f} | "
          f"差值（整数单位）={error_units:g} | 超阈值客户={clipped_customers}", flush=True)
    return lp_units


def _prepare_check(
    rows: Iterable[Q9Row],
) -> tuple[Q9LPInputs, dict[int, Decimal], dict[int, Decimal]]:
    """一次遍历同时准备 LP 输入和按原金额独立统计的客户总额。"""
    if not __debug__:
        raise RuntimeError("核验需要开启断言，请用普通 Python 模式运行")
    revenue_totals: dict[int, Decimal] = defaultdict(Decimal)
    cost_totals: dict[int, Decimal] = defaultdict(Decimal)

    def observed_rows() -> Iterator[Q9Row]:
        for row in rows:
            # 参考路径直接累加 SQL 返回的 Decimal，独立于 LP 矩阵及变量边界。
            revenue_totals[row.private_entity_id] += row.revenue
            cost_totals[row.private_entity_id] += row.cost
            yield row

    inputs = build_q9_lp_inputs(observed_rows())
    if not revenue_totals:
        raise ValueError("当前 Q9 核验需要非空明细")
    return inputs, revenue_totals, cost_totals


def check_single_threshold(rows: Iterable[Q9Row], tau_units: int = TAU_UNITS) -> None:
    """使用同一批明细，分别核对两项 LP 的最优值、变量边界与客户约束。"""
    if type(tau_units) is not int or tau_units < 0:
        raise ValueError("阈值必须是非负整数金额单位")
    inputs, revenue_totals, cost_totals = _prepare_check(rows)
    tau = Decimal(tau_units) / MONEY_SCALE
    print(f"阈值={tau_units} 个整数单位（原金额 {tau:.4f}），矩阵形状={inputs.matrix.shape}")
    _check_component("收入", inputs.matrix, inputs.revenue_bounds, inputs.row_customers, revenue_totals, tau_units)
    _check_component("成本", inputs.matrix, inputs.cost_bounds, inputs.row_customers, cost_totals, tau_units)
    print("两项 LP 的目标值、明细边界和逐客户保留金额均核验通过")


def check_all_thresholds(rows: Iterable[Q9Row], config: ExperimentConfig) -> dict:
    """先从公开上界确定两组阈值，再读明细；所有候选都经过 LP 和参考值核验。"""
    public = q9_sensitivity_bounds(config)
    revenue_thresholds = generate_thresholds(public.revenue_units)
    cost_thresholds = generate_thresholds(public.cost_units)
    inputs, revenue_totals, cost_totals = _prepare_check(rows)
    print(f"矩阵形状={inputs.matrix.shape}，收入候选={len(revenue_thresholds)}，"
          f"成本候选={len(cost_thresholds)}", flush=True)
    components = {}
    for key, label, sensitivity, thresholds, bounds, totals in (
        ("revenue", "收入", public.revenue_units, revenue_thresholds, inputs.revenue_bounds, revenue_totals),
        ("cost", "成本", public.cost_units, cost_thresholds, inputs.cost_bounds, cost_totals),
    ):
        tolerance = Decimal(str(TOLERANCE_UNITS))
        values = []
        previous = Decimal(0)
        for tau_units in thresholds:
            current = _check_component(label, inputs.matrix, bounds, inputs.row_customers, totals, tau_units)
            if current + tolerance < previous:
                raise AssertionError(f"{label}截断答案在阈值 {tau_units} 处下降")
            values.append(float(current))
            previous = current

        true_amount = sum(totals.values(), Decimal(0))
        if abs(previous - true_amount * MONEY_SCALE) > tolerance:
            raise AssertionError(f"{label}最后一个候选未恢复原始总额")
        components[key] = {
            "sensitivity_bound_units": sensitivity, "thresholds_units": thresholds,
            "truncated_values_units": values, "true_amount": str(true_amount),
        }
        print(f"{label} {len(thresholds)} 个候选通过单调性核验，最后恢复原金额 {true_amount:.4f}", flush=True)
    return {"scale_factor": config.scale_factor, "database": config.database,
            "money_scale": MONEY_SCALE, "components": components}


def main(argv: list[str] | None = None) -> None:
    """兼容旧模块命令，统一由 cli.check.q9 解析参数并运行核验。"""
    from r2t.cli.check.q9 import main as run_check

    run_check(argv)


if __name__ == "__main__":
    main()
