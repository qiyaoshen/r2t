"""读取已保存的 Q3 SUM 或 COUNT 实验，比较公开范围裁剪前后；不访问数据库或重新抽噪声。

python -m r2t.cli.run.compare_clipping results/原实验.json [results/另一实验.json]
原报告保持不变，另存带来源路径、摘要和逐次对应结果的对照报告。
"""

import argparse
from datetime import datetime
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from r2t.queries.q3.postprocessing import compare_report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    args = parser.parse_args()
    for source in args.reports:
        source = source.resolve()
        original_bytes = source.read_bytes()
        comparison = compare_report(json.loads(original_bytes))
        comparison["source_path"] = str(source)
        comparison["source_sha256"] = sha256(original_bytes).hexdigest()
        print(f"\n来源：{source.name}")
        unit = "条" if comparison["aggregation"] == "count" else "原金额"
        upper = Decimal(comparison["answer_upper_bound_units"]) / comparison["unit_scale"]
        print(f"{comparison['aggregation'].upper()} 公开上限（{unit}）：{upper}")
        print("epsilon | 改变次数 | 平均相对误差：原始→裁剪 | 中位相对误差：原始→裁剪")
        for item in comparison["comparisons"]:
            before, after = item["raw_summary"], item["clipped_summary"]
            print(
                f"{item['epsilon']:g} | {item['changed_count']}/{before['num_runs']} | "
                f"{before['mean_relative_error']:.2%} → {after['mean_relative_error']:.2%} | "
                f"{before['median_relative_error']:.2%} → {after['median_relative_error']:.2%}"
            )
        timestamp = datetime.now(ZoneInfo("Asia/Hong_Kong")).strftime("%Y%m%d_%H%M%S_%f")
        output = source.parent / f"{source.stem}_clipping_{timestamp}.json"
        with output.open("x", encoding="utf-8") as file:
            json.dump(comparison, file, ensure_ascii=False, indent=2, allow_nan=False)
        if source.read_bytes() != original_bytes:
            raise RuntimeError("原报告在比较期间发生变化")
        print(f"对照报告：{output}")


if __name__ == "__main__":
    main()
