"""Q3 业务筛选版本；所有版本保留 customer→orders→lineitem 的连接条件。"""
from pathlib import Path

VARIANTS = ("filtered", "unfiltered")


def query_paths(sql_dir: Path, aggregation: str, variant: str) -> tuple[Path, Path]:
    """显式选取已维护的 SQL 文件，不通过删改任意 SQL 文本生成查询。"""
    if variant not in VARIANTS or aggregation not in ("sum", "count"):
        raise ValueError("不支持的 Q3 版本或聚合类型")
    prefix = "q3" if variant == "filtered" else "q3_unfiltered"
    scalar = f"{prefix}_scalar.sql" if aggregation == "sum" else f"{prefix}_count_scalar.sql"
    return sql_dir / scalar, sql_dir / f"{prefix}_full_join.sql"
