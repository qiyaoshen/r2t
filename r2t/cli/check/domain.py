"""内部实验准备检查：公开上界 → 候选阈值 → 数据是否符合范围。

不求解 LP、不加噪；检查结果不能作为差分隐私输出发布。
此检查只针对当前快照，后续实验运行必须保证数据未变化或重新检查。
运行：python -m r2t.cli.check.domain。
"""

from decimal import Decimal
import argparse
from r2t.config import EXPERIMENTS, DEFAULT_SCALE, get_experiment_config
from r2t.queries.q3.variants import VARIANTS

from r2t.queries.tpch import MONEY_SCALE, bounds_for_dataset
from r2t.queries.q3.domain import check_q3_domain, q3_sensitivity_bound
from r2t.core.mechanism import generate_thresholds


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=tuple(EXPERIMENTS), default=DEFAULT_SCALE)
    parser.add_argument("--variant", choices=VARIANTS, default="filtered")
    args = parser.parse_args()
    config = get_experiment_config(args.scale)
    bounds = bounds_for_dataset(config)
    # 先固定上界与候选，再读取数据库验证；私有统计量不参与参数选择。
    sensitivity_units = q3_sensitivity_bound(bounds)
    thresholds = generate_thresholds(sensitivity_units)

    print(f"公开订单容量上限：{bounds.max_orders}")
    print(f"公开每单明细数上限：{bounds.max_lines_per_order}")
    print(f"公开每条贡献上限（原金额）：{bounds.max_line_contribution}")
    print(f"敏感度安全上界（原金额）：{Decimal(sensitivity_units) / MONEY_SCALE}")
    print(f"敏感度安全上界（整数单位）：{sensitivity_units}")
    print(f"候选阈值数量：{len(thresholds)}")
    print(f"首个候选（整数单位）：{thresholds[0]}")
    print(f"末个候选（整数单位）：{thresholds[-1]}")

    check_q3_domain(bounds, database=config.database)
    print("当前实验数据符合公开范围（仅内部诊断）")


if __name__ == "__main__":
    main()
