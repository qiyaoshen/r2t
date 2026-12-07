"""Q3 单客户归属的独立参考值及 LP 验证；不是生产计算的替代实现。"""
from collections import Counter, defaultdict
from decimal import Decimal
import numpy as np
from scipy.optimize import OptimizeResult
from scipy.sparse import csr_array
from r2t.core.lp import Bounds, solve_truncation_lp
from r2t.queries.q3.sum import Q3Row, build_q3_lp_inputs
from r2t.queries.q3.count import build_q3_count_lp_inputs
from r2t.core.validation import validate_lp_feasibility
from r2t.queries.tpch import MONEY_SCALE, to_integer_units

MONEY_TOLERANCE = 1e-6  # 原金额误差容差，不是隐私预算。
UNIT_TOLERANCE = MONEY_TOLERANCE * MONEY_SCALE  # 0.01 整数金额单位，严格程度不变。


def summarize_customers(rows: list[Q3Row]) -> dict[int, Decimal]:
    """计算 S_Q(I, t_j)：同一客户在所有符合条件订单中的明细贡献之和。"""
    totals = defaultdict(lambda: Decimal("0"))
    for customer_id, _, _, contribution in rows:
        totals[customer_id] += contribution
    return dict(totals)


def capped_sum(customer_totals: dict[int, Decimal], tau: Decimal) -> Decimal:
    """Q3 的闭式参考值：每个客户独立 cap 后求和，不传给求解器。"""
    if tau < 0:
        raise ValueError("tau 不能为负数")
    return sum(
        (min(total, tau) for total in customer_totals.values()),
        Decimal("0"),
    )


def solve_and_check(
    A_ub: np.ndarray | csr_array,
    bounds: Bounds,
    customer_totals: dict[int, Decimal],
    tau: Decimal,
) -> tuple[OptimizeResult, Decimal, float]:
    """tau 和返回的参考值使用原金额；result 和 error_units 使用整数金额单位。"""
    tau_units = to_integer_units(tau)
    result = solve_truncation_lp(A_ub, bounds, tau_units)
    expected, error_units = validate_lp_result(result, A_ub, bounds, customer_totals, tau_units)
    return result, expected, error_units


def validate_lp_result(
    result: OptimizeResult,
    A_ub: np.ndarray | csr_array,
    bounds: Bounds,
    customer_totals: dict[int, Decimal],
    tau_units: int,
) -> tuple[Decimal, float]:
    """核对已求得的 LP 结果；阈值和误差使用整数金额单位，参考值使用原金额。"""
    tau = Decimal(tau_units) / MONEY_SCALE
    # 先独立地按原金额计算闭式答案，再精确换算，避免两条路径混用单位。
    expected = capped_sum(customer_totals, tau)
    expected_units = to_integer_units(expected)
    error_units = abs(-result.fun - expected_units)
    assert error_units <= UNIT_TOLERANCE, f"tau={tau}：LP 与闭式截断结果不一致"

    validate_lp_feasibility(result, A_ub, bounds, tau_units, UNIT_TOLERANCE)
    return expected, error_units



COUNT_TOLERANCE = 1e-6  # 条数单位的数值容差，不复用金额容差或金额倍率。


def check_count_thresholds(rows, true_count, thresholds) -> None:
    """用各客户 min(明细数, tau) 之和，独立核对 LP 目标和可行性。"""
    counts = Counter(row[0] for row in rows)
    assert true_count == len(rows) == sum(counts.values())
    matrix, bounds = build_q3_count_lp_inputs(rows)
    print(f"COUNT={true_count}；有贡献客户={len(counts)}；矩阵={matrix.shape}")
    previous = None
    max_error = 0.0
    # tau=0 是额外边界测试，不计入公开候选数量。
    for tau in (0, *thresholds):
        result = solve_truncation_lp(matrix, bounds, tau)
        answer = -result.fun
        expected = sum(min(count, tau) for count in counts.values())
        error = abs(answer - expected)
        assert error <= COUNT_TOLERANCE, f"tau={tau}：LP 与闭式计数不一致"
        validate_lp_feasibility(result, matrix, bounds, tau, COUNT_TOLERANCE)
        assert previous is None or answer >= previous - COUNT_TOLERANCE
        previous = answer
        max_error = max(error, max_error)
        print(f"tau={tau} | LP={answer:.6f} | 参考值={expected} | 差值={error:.3e}", flush=True)
    assert abs(previous - true_count) <= COUNT_TOLERANCE
    print(f"全部 {len(thresholds)} 个候选及 tau=0 边界通过；最大差值={max_error:.3e}")



# 以下手动测试阈值仍以原金额表达，在调用求解器前统一换算。
SINGLE_TAU = Decimal("100000")
TEST_THRESHOLDS = tuple(map(Decimal, ("0", "50000", "100000", "200000")))



def check_single_threshold(
    A_ub: np.ndarray | csr_array,
    bounds: Bounds,
    customer_totals: dict[int, Decimal],
    tau: Decimal,
) -> None:
    """展示一个阈值的求解状态、目标值和变量检查结果，便于逐项理解。"""
    result, expected, error_units = solve_and_check(A_ub, bounds, customer_totals, tau)
    print(f"求解是否成功：{result.success}")
    print(f"求解器信息：{result.message}")
    print(f"LP 截断答案：{-result.fun / MONEY_SCALE:.10f}")
    print(f"闭式截断答案：{float(expected):.10f}")
    print(f"绝对差值（原金额）：{error_units / MONEY_SCALE:.10f}")
    print("单阈值 LP 答案核对通过")
    print(f"LP 返回的变量数量：{len(result.x)}")
    print(f"客户最大保留贡献：{(A_ub @ result.x).max() / MONEY_SCALE:.6f}")
    print("全部 LP 约束校验通过")


def check_multiple_thresholds(
    A_ub: np.ndarray | csr_array,
    bounds: Bounds,
    customer_totals: dict[int, Decimal],
    true_revenue: Decimal,
) -> None:
    """验证不同阈值的正确性、单调性，以及足够大阈值下恢复真实答案。"""
    # 此数据相关值只用于内部边界测试，不是公开全局敏感度 GS_Q。
    max_customer_total = max(customer_totals.values())
    thresholds = sorted({*TEST_THRESHOLDS, max_customer_total})
    previous_units = None
    true_revenue_units = to_integer_units(true_revenue)

    for tau in thresholds:
        result, expected, error_units = solve_and_check(A_ub, bounds, customer_totals, tau)
        lp_units = -result.fun

        if previous_units is not None:
            assert lp_units >= previous_units - UNIT_TOLERANCE, "阈值放宽后答案不应下降"
        previous_units = lp_units

        if tau == max_customer_total:
            assert abs(lp_units - true_revenue_units) <= UNIT_TOLERANCE, "应恢复真实答案"

        print(
            f"tau={tau} | LP={lp_units / MONEY_SCALE:.4f} | "
            f"参考值={expected} | 差值={error_units / MONEY_SCALE:.3e}"
        )

    print("多阈值测试全部通过")



def check_sum_manual(rows, true_revenue) -> None:
    """保留教学用单阈值和手动多阈值检查，不产生噪声。"""
    totals = summarize_customers(rows)
    matrix, bounds = build_q3_lp_inputs(rows)
    print(f"约束矩阵形状：{matrix.shape}；变量边界数量：{len(bounds)}")
    check_single_threshold(matrix, bounds, totals, SINGLE_TAU)
    check_multiple_thresholds(matrix, bounds, totals, true_revenue)

def check_sum_thresholds(rows, true_revenue, thresholds) -> None:
    """核对全部公开候选的独立答案、约束及单调性。"""
    customer_totals = summarize_customers(rows)
    assert true_revenue == sum((row[3] for row in rows), Decimal(0))
    assert true_revenue == sum(customer_totals.values(), Decimal(0))
    A_ub, bounds = build_q3_lp_inputs(rows)
    true_units = to_integer_units(true_revenue)

    print(f"候选阈值数量：{len(thresholds)}")
    print(f"约束矩阵形状：{A_ub.shape}；矩阵和变量边界仅构造一次")
    previous_units = None
    max_error_units = 0.0
    checked_count = 0

    for index, tau_units in enumerate(thresholds, start=1):
        # 候选已经是整数金额单位，直接传入 LP，不能再次乘 MONEY_SCALE。
        result = solve_truncation_lp(A_ub, bounds, tau_units)
        expected, error_units = validate_lp_result(
            result, A_ub, bounds, customer_totals, tau_units
        )
        lp_units = -result.fun
        if previous_units is not None:
            assert lp_units >= previous_units - UNIT_TOLERANCE, "阈值放宽后答案不应下降"
        previous_units = lp_units
        max_error_units = max(max_error_units, error_units)
        checked_count += 1

        # 即使已恢复真实答案，也继续验证全部公开候选，不按数据提前停止。
        tau_money = Decimal(tau_units) / MONEY_SCALE
        print(
            f"[{index:02d}/{len(thresholds)}] tau_units={tau_units} | "
            f"tau_money={tau_money:.4f} | LP_money={lp_units / MONEY_SCALE:.4f} | "
            f"参考值={expected:.4f} | 差值（原金额）={error_units / MONEY_SCALE:.3e}", flush=True
        )

    assert checked_count == len(thresholds), "应验证全部候选"
    assert previous_units is not None
    assert abs(previous_units - true_units) <= UNIT_TOLERANCE, "最后一个候选应恢复真实答案"
    print(f"全部 {checked_count} 个候选的答案、约束和单调性校验通过")
    print(f"最大绝对差值（原金额）：{max_error_units / MONEY_SCALE:.3e}")
    print(f"最后一个候选恢复真实答案：{true_revenue}")
