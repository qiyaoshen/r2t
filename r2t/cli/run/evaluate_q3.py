"""Q3 合成数据评估入口；全部样本保留，真值和种子仅用于内部实验。

--scale 0.125 --aggregation sum --variant filtered（默认）或 unfiltered。
去筛选版本保留连接；运行期间数据库应保持不变。计时不含进程启动及报告写入。
"""
import argparse
from r2t.paths import RESULTS_DIR
import platform

import numpy as np
import scipy

from r2t.config import DEFAULT_SCALE, EXPERIMENTS, get_experiment_config
from r2t.experiments.runner import solve_candidates, run_budget_experiments, save_report
from r2t.queries.q3.prepare import prepare_q3
from r2t.queries.q3.variants import VARIANTS

# 论文 §3.2 描述 epsilon 的典型范围为 0.1～10；本列表是事先商定的实验网格，
# 不是论文原始网格，也不是根据本次结果挑选的配置。
# beta=0.1 来源于 §10.1；每组 200 次是本项目的实验设计。
# https://www.cse.ust.hk/~yike/R2T.pdf
# 不沿用论文 §10.1 去掉最好/最差运行的做法，本实验保存并统计所有样本。
EPSILONS = (0.1, 0.2, 0.4, 0.8, 1.6, 3.2, 6.4, 10.0)
BETA = 0.1
NUM_RUNS = 200



def show_progress(index: int, total: int) -> None:
    if index == 1 or index % 8 == 0 or index == total:
        print(f"LP：{index}/{total} 个候选完成", flush=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=tuple(EXPERIMENTS), default=DEFAULT_SCALE)
    parser.add_argument("--aggregation", choices=("sum", "count"), default="sum")
    parser.add_argument("--variant", choices=VARIANTS, default="filtered")
    args = parser.parse_args(argv)
    prepared = prepare_q3(get_experiment_config(args.scale), args.aggregation, args.variant)
    meta = prepared.metadata
    print(f"Q3 {args.aggregation.upper()}；SF={args.scale}；版本={args.variant}", flush=True)
    print(f"真实答案：{meta.get('true_revenue', meta.get('true_count'))}；候选：{len(prepared.thresholds)}", flush=True)
    print(f"矩阵：{meta['matrix']['shape']}；CSR 存储：{meta['matrix']['storage_bytes'] / 1024**2:.2f} MiB", flush=True)
    values, lp_seconds = solve_candidates(prepared.matrix, prepared.bounds, prepared.thresholds, progress=show_progress)
    entropy, experiments = run_budget_experiments(
        prepared.thresholds, values, prepared.true_units, EPSILONS, BETA, NUM_RUNS,
    )
    report = {
        "report_version": 2, "purpose": "Internal synthetic-data evaluation; all runs retained",
        **meta, "postprocessing": "none", "beta": BETA, "epsilons": EPSILONS,
        "num_runs_per_epsilon": NUM_RUNS, "seed_entropy": entropy,
        "numpy_version": np.__version__, "scipy_version": scipy.__version__,
        "python_version": platform.python_version(), "bit_generator": "PCG64",
        "thresholds_units": prepared.thresholds, "truncated_values_units": values,
        "timing": {
            "clock": "perf_counter", "unit": "seconds", **prepared.timing,
            "scope": "One observation per preparation stage; LP reused across noise runs; no end-to-end benchmark",
            "lp_per_threshold_seconds": lp_seconds, "lp_total_seconds": sum(lp_seconds),
        },
        "experiments": experiments,
    }
    prefix = "q3_count" if args.aggregation == "count" else "q3"
    if args.variant != "filtered":
        prefix += "_unfiltered"
    output = save_report(report, RESULTS_DIR, f"{prefix}_sf{args.scale}")
    print("epsilon | 零输出比例 | 平均相对误差 | 中位相对误差")
    for item in experiments:
        s = item["summary"]
        print(f"{item['epsilon']:g} | {s['zero_fraction']:.1%} | {s['mean_relative_error']:.2%} | {s['median_relative_error']:.2%}")
    t = prepared.timing
    print(f"耗时（秒）：范围检查={t['domain_check_seconds']:.4f}；查询与读取={t['load_seconds']:.4f}；"
          f"LP 输入构造={t['build_lp_inputs_seconds']:.4f}；全部 LP={sum(lp_seconds):.4f}")
    print("平均加噪耗时（毫秒/次，仅使用已缓存的 LP 结果）：")
    for item in experiments:
        print(f"epsilon={item['epsilon']:g}: {item['noise_mean_seconds_per_run'] * 1000:.4f}")
    print(f"全部原始结果已保存：{output}")


if __name__ == "__main__":
    main()
