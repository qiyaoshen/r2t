"""SF=0.125 Q9 带噪利润实验；可选 --timing 从 MySQL 重新计算并计时。"""
import argparse
from decimal import Decimal
import json
from math import isfinite
from pathlib import Path

from r2t.config import get_experiment_config
from r2t.core.mechanism import generate_thresholds
from r2t.queries.tpch import MONEY_SCALE, to_integer_units
from r2t.queries.q9.domain import q9_sensitivity_bounds
from r2t.queries.q9.evaluation import evaluate_profit
from r2t.queries.q9.noise import ComponentCandidates

# 默认值沿用已验收的 Q9 单预算实验。--epsilon 表示每轮利润使用的总预算。
DEFAULT_EPSILON = 0.8
# 沿用 Q3 实验与论文 §10.1 的 beta 设置。
BETA = 0.1


def read_component(component: dict, public_bound: int) -> ComponentCandidates:
    thresholds = generate_thresholds(public_bound)
    if (component["sensitivity_bound_units"] != public_bound or
            list(thresholds) != component["thresholds_units"]):
        raise ValueError("报告的公开上界或候选阈值与当前 Q9 配置不符")
    values = component["truncated_values_units"]
    if len(values) != len(thresholds):
        raise ValueError("截断答案数量与阈值数量不一致")
    return ComponentCandidates(thresholds, values)


def write_result(path: Path, source: Path, scale_factor: str, result: dict) -> None:
    payload = {"candidate_report": source.name, "scale_factor": scale_factor,
               "money_scale": MONEY_SCALE, **result}
    with path.open("x", encoding="utf-8") as output:
        json.dump(payload, output, indent=2, allow_nan=False)
        output.write("\n")
    print(f"结果已保存：{path}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path, help="Q9 全候选核验生成的 JSON 文件")
    parser.add_argument("--epsilon", type=float, default=DEFAULT_EPSILON,
                        help="每轮 Q9 利润的总隐私预算，默认 %(default)s")
    parser.add_argument("--seed", type=int, help="合成数据复现用种子，省略时每次重新抽样")
    parser.add_argument("--timing", action="store_true", help="连续 3 次从 MySQL 读取、求解 LP 和加噪")
    parser.add_argument("--runs", type=int, help="每批独立加噪次数，准确性模式默认 1，计时模式默认 200")
    parser.add_argument("--output", type=Path, help="将所有轮次和摘要保存到新的 JSON 文件")
    args = parser.parse_args(argv)
    if args.runs is None:
        args.runs = 200 if args.timing else 1
    if not isfinite(args.epsilon) or args.epsilon <= 0:
        parser.error("--epsilon 须为有限正数")
    if args.runs < 1:
        parser.error("--runs 须为正整数")
    if args.seed is not None and args.seed < 0:
        parser.error("--seed 须为非负整数")
    if args.output and args.output.exists():
        parser.error("--output 须指向新文件")
    report = json.loads(args.report.read_text(encoding="utf-8"))
    config = get_experiment_config("0.125")
    if (report["database"] != config.database or report["scale_factor"] != config.scale_factor
            or report["money_scale"] != MONEY_SCALE):
        raise ValueError("请提供 SF=0.125 且金额单位为 0.0001 的 Q9 候选报告")
    bounds = q9_sensitivity_bounds(config)
    components = report["components"]
    revenue = read_component(components["revenue"], bounds.revenue_units)
    cost = read_component(components["cost"], bounds.cost_units)
    if args.timing:
        from r2t.queries.q9.timing import benchmark

        result = benchmark(config.database, revenue, cost, epsilon=args.epsilon, beta=BETA,
                           noise_runs=args.runs, seed=args.seed)
        med = result["medians_seconds"]
        print(f"三次中位数：读取 {med['read']:.3f} 秒，构建估算 {med['build_estimate']:.3f} 秒，"
              f"收入 LP {med['revenue_lp']:.3f} 秒，成本 LP {med['cost_lp']:.3f} 秒，"
              f"缓存候选后每轮加噪 {1000 * med['noise_mean']:.3f} 毫秒")
        if args.output:
            write_result(args.output, args.report, config.scale_factor, result)
        return
    true_revenue = to_integer_units(Decimal(components["revenue"]["true_amount"]))
    true_cost = to_integer_units(Decimal(components["cost"]["true_amount"]))
    truth = true_revenue - true_cost
    result = evaluate_profit(revenue, cost, true_profit_units=truth, epsilon=args.epsilon, beta=BETA,
                             num_runs=args.runs, seed=args.seed)

    print(f"总 ε={args.epsilon}, β={BETA}；每个分量 ε={args.epsilon/2}, β={BETA/2}")
    print(f"候选数：收入 {len(revenue.thresholds_units)}，成本 {len(cost.thresholds_units)}")
    if args.runs == 1:
        trial = result["runs"][0]
        for label, key in (("带噪收入", "revenue_units"), ("带噪成本", "cost_units"),
                           ("带噪利润", "profit_units")):
            print(f"{label}：{Decimal.from_float(trial[key]) / MONEY_SCALE:.4f}")
        error = Decimal.from_float(trial["absolute_error_units"]) / MONEY_SCALE
        print(f"真实利润：{Decimal(truth) / MONEY_SCALE:.4f}；绝对误差：{error:.4f}")
    else:
        summary = result["summary"]
        print(f"独立运行：{args.runs} 轮；真实利润：{Decimal(truth) / MONEY_SCALE:.4f}")
        if truth:
            print(f"中位相对误差：{summary['median_relative_error']:.2%}")
            print(f"平均相对误差：{summary['mean_relative_error']:.2%}")
        else:
            print("真实利润为零，相对误差无定义。")

    if args.output:
        write_result(args.output, args.report, config.scale_factor, result)


if __name__ == "__main__":
    main()
