"""从 MySQL 流式读取 Q9，测量生成一项带噪利润的各阶段耗时。"""
from collections.abc import Iterator
from contextlib import closing
from itertools import islice
import math
import platform
from secrets import randbits
from statistics import median
from time import perf_counter

import numpy as np
import scipy

from r2t.experiments.runner import solve_candidates
from r2t.queries.q9.data import Q9Row, iter_q9_rows
from r2t.queries.q9.inputs import build_q9_lp_inputs
from r2t.queries.q9.noise import ComponentCandidates, privatize_profit
from r2t.queries.q9.validation import TOLERANCE_UNITS


BATCH_SIZE = 1000
PASSES = 3


def measure_pass(database: str, revenue_ref: ComponentCandidates, cost_ref: ComponentCandidates,
                 *, epsilon: float, beta: float, seeds: range) -> dict:
    """从首批数据读取前计到首个利润产生；随后完成整组加噪，再核对快照。"""
    if not seeds:
        raise ValueError("至少需要一次加噪")
    read_seconds = 0.0

    def timed_rows(source: Iterator[Q9Row]) -> Iterator[Q9Row]:
        nonlocal read_seconds
        while True:
            started = perf_counter()
            batch = list(islice(source, BATCH_SIZE))
            read_seconds += perf_counter() - started
            if not batch:
                return
            yield from batch

    started = perf_counter()
    with closing(iter_q9_rows(database=database, batch_size=BATCH_SIZE)) as source:
        inputs = build_q9_lp_inputs(timed_rows(source))
    prepared = perf_counter() - started

    # 两组均重新求解，快照只提供已核验过的公开阈值和计时后的对照答案。
    revenue_values, revenue_seconds = solve_candidates(
        inputs.matrix, inputs.revenue_bounds, revenue_ref.thresholds_units)
    cost_values, cost_seconds = solve_candidates(
        inputs.matrix, inputs.cost_bounds, cost_ref.thresholds_units)
    revenue = ComponentCandidates(revenue_ref.thresholds_units, revenue_values)
    cost = ComponentCandidates(cost_ref.thresholds_units, cost_values)

    def draw(seed: int) -> float:
        return privatize_profit(revenue, cost, epsilon=epsilon, beta=beta, seed=seed).profit_units

    noise_started = perf_counter()
    first_profit = draw(seeds[0])
    first_finished = perf_counter()
    for seed in seeds[1:]:
        draw(seed)
    noise_elapsed = perf_counter() - noise_started

    components = {}
    for name, fresh, reference, durations in (
        ("revenue", revenue, revenue_ref, revenue_seconds),
        ("cost", cost, cost_ref, cost_seconds),
    ):
        differences = [abs(value - target) for value, target in
                       zip(fresh.truncated_values_units, reference.truncated_values_units, strict=True)]
        if not all(math.isfinite(d) and d <= TOLERANCE_UNITS for d in differences):
            raise ValueError(f"{name} 的 LP 结果与已验收快照不一致")
        components[name] = {"values_units": fresh.truncated_values_units,
                            "per_threshold_seconds": durations,
                            "max_snapshot_difference_units": max(differences)}
    revenue_lp, cost_lp = sum(revenue_seconds), sum(cost_seconds)
    return {
        "matrix_shape": list(inputs.matrix.shape), "components": components,
        "first_seed": seeds[0], "first_profit_units": first_profit,
        "seconds": {"read": read_seconds, "build_estimate": prepared - read_seconds, "prepare": prepared,
                    "revenue_lp": revenue_lp, "cost_lp": cost_lp, "lp_total": revenue_lp + cost_lp,
                    "noise_batch": noise_elapsed, "noise_mean": noise_elapsed / len(seeds),
                    "from_db_to_first_profit": first_finished - started},
    }


def benchmark(database: str, revenue: ComponentCandidates, cost: ComponentCandidates, *,
              epsilon: float, beta: float, noise_runs: int, seed: int | None) -> dict:
    first_seed = seed if seed is not None else randbits(128)
    passes = []
    for index in range(PASSES):
        # 每次完整测量使用一段互不重叠的种子；各轮由 privatize_profit 派生两条随机流。
        start = first_seed + index * noise_runs
        print(f"第 {index + 1}/{PASSES} 次：读取 MySQL 并重新求解两组 LP…", flush=True)
        result = measure_pass(database, revenue, cost, epsilon=epsilon, beta=beta,
                              seeds=range(start, start + noise_runs))
        passes.append(result)
        seconds = result["seconds"]
        print(f"  候选核对通过，从读取到首个利润 {seconds['from_db_to_first_profit']:.3f} 秒，"
              f"全部 LP {seconds['lp_total']:.3f} 秒", flush=True)
    medians = {key: median(p["seconds"][key] for p in passes) for key in passes[0]["seconds"]}
    return {
        "database": database, "epsilon": epsilon, "beta": beta, "first_seed": first_seed,
        "batch_size": BATCH_SIZE, "noise_runs_per_pass": noise_runs,
        "clock": "perf_counter", "snapshot_tolerance_units": TOLERANCE_UNITS,
        "scope": "客户端流式读取含连接、执行、取数与行转换；构建为准备总时间减读取。"
                 "从读取到首个利润为实测墙钟时间，包含完整 LP 和首轮加噪。"
                 "加噪批次均值包含首轮；快照核验和报告写入在计时外。",
        "environment": {"python": platform.python_version(), "numpy": np.__version__,
                        "scipy": scipy.__version__, "os": platform.system(), "arch": platform.machine()},
        "thresholds_units": {"revenue": revenue.thresholds_units, "cost": cost.thresholds_units},
        "passes": passes, "medians_seconds": medians,
    }
