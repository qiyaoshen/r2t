"""核验 SF=0.125 的 Q9 收入和成本 LP；默认单阈值，可选全部候选。"""
import argparse
from contextlib import closing
import json
from pathlib import Path

from r2t.config import get_experiment_config
from r2t.queries.q9.data import iter_q9_rows
from r2t.queries.q9.validation import check_all_thresholds, check_single_threshold


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-thresholds", action="store_true", help="求解并核验两组完整候选")
    parser.add_argument("--output", type=Path, help="全候选通过后，将两组截断答案保存到新的 JSON 文件")
    args = parser.parse_args(argv)
    if args.output and (not args.all_thresholds or args.output.exists()):
        parser.error("--output 需要 --all-thresholds 且目标文件须不存在")
    config = get_experiment_config("0.125")
    with closing(iter_q9_rows(database=config.database)) as rows:
        if not args.all_thresholds:
            check_single_threshold(rows)
            return
        report = check_all_thresholds(rows, config)
    if args.output:
        with args.output.open("x", encoding="utf-8") as file:
            json.dump(report, file, indent=2, allow_nan=False)
        print(f"已保存核验后的候选答案：{args.output}")


if __name__ == "__main__":
    main()
