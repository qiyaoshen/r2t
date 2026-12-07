"""核验 SF=0.125 的 Q9 实验库与七份 DBGEN 文件。"""
import argparse
import json

from r2t.config import get_experiment_config
from r2t.database.q9_setup import prepare_q9_data
from r2t.paths import DATA_DIR


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="在已有的基础三表库中补齐四表，默认只读核验")
    args = parser.parse_args(argv)
    config = get_experiment_config("0.125")
    result = prepare_q9_data(config, DATA_DIR / f"sf{config.scale_factor}", install=args.install)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
