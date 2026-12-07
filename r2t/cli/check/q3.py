"""Q3 统一检查入口：SUM/COUNT 全候选，或 SUM 教学手动阈值；不加噪。"""
import argparse
from r2t.config import EXPERIMENTS, DEFAULT_SCALE, get_experiment_config
from r2t.queries.q3.sum import SQL_DIR, load_q3_data
from r2t.queries.q3.count import load_q3_count_data, q3_count_sensitivity_bound
from r2t.queries.q3.domain import check_q3_domain, q3_sensitivity_bound
from r2t.queries.q3.variants import VARIANTS
from r2t.queries.q3.validation import check_sum_manual, check_sum_thresholds, check_count_thresholds
from r2t.core.mechanism import generate_thresholds
from r2t.queries.tpch import bounds_for_dataset


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scale", choices=tuple(EXPERIMENTS), default=DEFAULT_SCALE)
    parser.add_argument("--aggregation", choices=("sum", "count"), default="sum")
    parser.add_argument("--variant", choices=VARIANTS, default="filtered")
    parser.add_argument("--mode", choices=("candidates", "manual"), default="candidates")
    args = parser.parse_args(argv)
    if args.mode == "manual" and args.aggregation != "sum":
        parser.error("manual 模式目前只支持 SUM；COUNT 请使用 candidates")
    config = get_experiment_config(args.scale)
    bounds = bounds_for_dataset(config)
    sensitivity = (q3_sensitivity_bound if args.aggregation == "sum" else q3_count_sensitivity_bound)(bounds)
    thresholds = generate_thresholds(sensitivity)
    check_q3_domain(bounds, database=config.database)
    loader = load_q3_data if args.aggregation == "sum" else load_q3_count_data
    truth, rows = loader(SQL_DIR, database=config.database, variant=args.variant)
    print(f"Q3 {args.aggregation.upper()}；SF={args.scale}；版本={args.variant}；模式={args.mode}")
    if args.mode == "manual":
        check_sum_manual(rows, truth)
    elif args.aggregation == "sum":
        check_sum_thresholds(rows, truth, thresholds)
    else:
        check_count_thresholds(rows, truth, thresholds)


if __name__ == "__main__":
    main()
