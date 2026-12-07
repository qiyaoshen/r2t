"""从 SF=0.125 的候选快照和八份逐轮结果重算 Q9 误差表。"""
from decimal import Decimal
import json
from pathlib import Path
from statistics import mean, median


DIRECTORY = Path(__file__).resolve().parent
CANDIDATES = DIRECTORY.parent / "q9_sf0125_validated_candidates_20261202.json"
BUDGETS = (0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4, 10.0)


def calculate() -> dict:
    snapshot = json.loads(CANDIDATES.read_text(encoding="utf-8"))
    components = snapshot["components"]
    scale = snapshot["money_scale"]
    revenue = Decimal(components["revenue"]["true_amount"])
    cost = Decimal(components["cost"]["true_amount"])
    truth = (revenue - cost) * scale
    if truth != int(truth) or truth == 0:
        raise ValueError("本次快照的真实利润应为非零整数单位")
    truth_units = int(truth)

    rows = []
    for epsilon in BUDGETS:
        # 0.8 直接引用已验收的结果，其余预算的种子在实验前按预算确定。
        name = (f"epsilon_{epsilon:g}.json" if epsilon != 0.8 else
                "../q9_sf0125_epsilon08_runs200_seed691009.json")
        seed = 691009 if epsilon == 0.8 else 69101000 + round(10 * epsilon)
        group = json.loads((DIRECTORY / name).read_text(encoding="utf-8"))
        settings = (group["epsilon"], group["beta"], group["seed"], group["scale_factor"],
                    group["candidate_report"], group["money_scale"], group["true_profit_units"])
        if settings != (epsilon, 0.1, seed, "0.125", CANDIDATES.name, scale, truth_units):
            raise ValueError(f"{name} 的实验参数或真实利润不匹配")
        runs = group["runs"]
        if len(runs) != 200 or group["summary"]["num_runs"] != 200:
            raise ValueError(f"{name} 应有 200 轮")
        errors = []
        for number, run in enumerate(runs, 1):
            profit = run["revenue_units"] - run["cost_units"]
            absolute_error = abs(profit - truth_units)
            error = absolute_error / abs(truth_units)
            if (number, profit, absolute_error, error) != (
                run["run"], run["profit_units"], run["absolute_error_units"], run["relative_error"]
            ):
                raise ValueError(f"{name} 第 {number} 轮的利润或误差不一致")
            errors.append(error)
        mid, avg, worst = median(errors), mean(errors), max(errors)
        if (mid, avg) != (group["summary"]["median_relative_error"], group["summary"]["mean_relative_error"]):
            raise ValueError(f"{name} 的逐轮结果与该组摘要不一致")
        rows.append({"epsilon": epsilon, "seed": seed, "report": name, "runs": len(runs),
                     "median_relative_error": mid, "mean_relative_error": avg,
                     "max_relative_error": worst, "max_error_run": errors.index(worst) + 1})
    return {"scale_factor": snapshot["scale_factor"], "beta": 0.1, "money_scale": scale,
            "true_profit_units": truth_units, "candidate_report": "../" + CANDIDATES.name,
            "total_runs": sum(row["runs"] for row in rows), "budgets": rows}


if __name__ == "__main__":
    result = calculate()
    if result != json.loads((DIRECTORY / "summary.json").read_text(encoding="utf-8")):
        raise SystemExit("重新计算的误差表与 summary.json 不一致")
    print("ε     轮数   中位相对误差   平均相对误差   最大相对误差")
    for row in result["budgets"]:
        print(f"{row['epsilon']:<4g}  {row['runs']:>3}   {row['median_relative_error']:>10.2%}   "
              f"{row['mean_relative_error']:>10.2%}   {row['max_relative_error']:>12.2%}")
    print(f"验收通过：8 个预算，共 {result['total_runs']:,} 轮。")
