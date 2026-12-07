"""与具体 SQL 无关的候选求解、重复加噪及报告保存。"""
from datetime import datetime
import json
from pathlib import Path
from time import perf_counter
from zoneinfo import ZoneInfo

import numpy as np

from r2t.core.lp import solve_truncation_lp
from r2t.experiments.metrics import summarize_errors
from r2t.core.mechanism import privatize_candidates


def solve_candidates(matrix, bounds, thresholds, *, progress=None):
    """每个公开阈值均求解一次，返回同顺序的目标值和耗时；不按数据提前停止。"""
    values, seconds = [], []
    for index, tau in enumerate(thresholds, 1):
        started = perf_counter()
        value = float(-solve_truncation_lp(matrix, bounds, tau).fun)
        seconds.append(perf_counter() - started)
        values.append(value)
        if progress is not None:
            progress(index, len(thresholds))
    return values, seconds


def run_budget_experiments(thresholds, values, true_units, epsilons, beta, num_runs, *, seed=None):
    """LP 已缓存；仅计量加噪循环。seed 只供合成数据实验复现，不是发布接口。

    真实值只交给误差统计，不参与 privatize_candidates。每组独立子随机流，
    每轮不重置生成器；所有输出保留，不筛除极端值。
    """
    if isinstance(num_runs, bool) or not isinstance(num_runs, int) or num_runs <= 0:
        raise ValueError("num_runs 必须为正整数")
    if not epsilons:
        raise ValueError("至少需要一个隐私预算")
    sequence = np.random.SeedSequence(seed)
    experiments = []
    for epsilon, child in zip(epsilons, sequence.spawn(len(epsilons)), strict=True):
        rng = np.random.default_rng(child)
        started = perf_counter()
        answers = [privatize_candidates(thresholds, values, epsilon, beta, rng) for _ in range(num_runs)]
        elapsed = perf_counter() - started
        experiments.append({
            "epsilon": epsilon, "spawn_key": list(child.spawn_key),
            "summary": summarize_errors(answers, true_units), "answers_units": answers,
            "noise_batch_seconds": elapsed, "noise_mean_seconds_per_run": elapsed / num_runs,
        })
    return sequence.entropy, experiments


def save_report(report: dict, output_dir: Path, prefix: str) -> Path:
    """以独立文件保存；排他创建防止覆盖，旧报告无需迁移。"""
    stamp = datetime.now(ZoneInfo("Asia/Hong_Kong")).strftime("%Y%m%d_%H%M%S_%f")
    output_dir.mkdir(exist_ok=True, parents=True)
    path = output_dir / f"{prefix}_epsilon_{stamp}.json"
    with path.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2, allow_nan=False)
    return path
