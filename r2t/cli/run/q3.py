"""Q3 单次 R2T 实验：SQL → 全部候选 LP → 加噪、下移、取最大值。

本脚本显示真实答案及误差，仅用于内部实验评估，不是私有结果发布接口。
复用当前非空 Q3 数据读取流程；运行期间数据库应保持不变，因为数据域
检查和查询使用不同连接。运行：python -m r2t.cli.run.q3。
"""

from decimal import Decimal
import argparse
from r2t.config import EXPERIMENTS, DEFAULT_SCALE, get_experiment_config
from r2t.queries.q3.variants import VARIANTS
from numpy.random import default_rng
from r2t.experiments.runner import solve_candidates
from r2t.queries.q3.prepare import prepare_q3
from r2t.core.mechanism import privatize_candidates
from r2t.queries.tpch import MONEY_SCALE


# 来源：R2T 论文 Section 10.1，PDF 第 10 页的实验设置。
# https://www.cse.ust.hk/~yike/R2T.pdf#page=10
# epsilon=0.8 是一轮完整运行的总隐私预算；beta=0.1 是准确性失败概率参数。
# 沿用论文默认值作为初次实验配置，未根据当前 SF=0.01 数据或误差调参。
EPSILON = 0.8
BETA = 0.1


def main(argv: list[str] | None = None) -> None:
    """完成一次实验；真实答案只在 R2T 计算结束后用于误差评估。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=tuple(EXPERIMENTS), default=DEFAULT_SCALE)
    parser.add_argument("--variant", choices=VARIANTS, default="filtered")
    args = parser.parse_args(argv)
    config = get_experiment_config(args.scale)
    prepared = prepare_q3(config, "sum", args.variant)
    thresholds = prepared.thresholds
    true_revenue = Decimal(prepared.metadata["true_revenue"])
    truncated_values, _seconds = solve_candidates(
        prepared.matrix, prepared.bounds, thresholds,
    )

    # 一轮运行只创建一个生成器，不设固定种子；固定种子留在可复现测试中。
    answer_units = privatize_candidates(
        thresholds, truncated_values, EPSILON, BETA, default_rng()
    )
    # 金额换算只发生在展示和评估阶段；Decimal 不会消除已有浮点计算误差。
    answer_money = Decimal.from_float(answer_units) / MONEY_SCALE
    absolute_error = abs(answer_money - true_revenue)

    print("Q3 单次 R2T 实验（含真实答案，仅内部评估）")
    print(f"epsilon={EPSILON} | beta={BETA}")
    print(f"候选数量：{len(thresholds)}；已完成全部 LP 求解及候选加噪")
    print(f"真实答案：{true_revenue}")
    print(f"R2T 答案（原金额）：{answer_money:.4f}")
    print(f"绝对误差（原金额）：{absolute_error:.4f}")


if __name__ == "__main__":
    main()
