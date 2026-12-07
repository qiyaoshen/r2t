"""Q3 适配层：公开配置 → 读取指定 SQL 版本 → 准备 LP 与报告元数据。"""
from dataclasses import asdict, dataclass
from hashlib import sha256
from time import perf_counter

from scipy.sparse import csr_array

from r2t.config import ExperimentConfig
from r2t.core.lp import Bounds
from r2t.queries.q3.sum import SQL_DIR, build_q3_lp_inputs, load_q3_data
from r2t.queries.q3.count import build_q3_count_lp_inputs, load_q3_count_data, q3_count_sensitivity_bound
from r2t.queries.q3.domain import check_q3_domain, q3_sensitivity_bound
from r2t.queries.q3.variants import query_paths
from r2t.core.mechanism import generate_thresholds
from r2t.queries.tpch import MONEY_SCALE, bounds_for_dataset, to_integer_units


@dataclass
class PreparedQuery:
    """数据只在内部评估使用；元数据含真值，不能当作私有结果发布。"""
    matrix: csr_array
    bounds: Bounds
    thresholds: tuple[int, ...]
    true_units: int
    metadata: dict
    timing: dict


def prepare_q3(config: ExperimentConfig, aggregation: str, variant: str) -> PreparedQuery:
    scalar_path, detail_path = query_paths(SQL_DIR, aggregation, variant)
    public_bounds = bounds_for_dataset(config)
    is_count = aggregation == "count"
    # 候选和上界在读取数据之前确定；过滤版本不改变公开数据域。
    sensitivity = (q3_count_sensitivity_bound if is_count else q3_sensitivity_bound)(public_bounds)
    thresholds = generate_thresholds(sensitivity)
    started = perf_counter()
    check_q3_domain(public_bounds, database=config.database)
    domain_seconds = perf_counter() - started
    started = perf_counter()
    loader = load_q3_count_data if is_count else load_q3_data
    truth, rows = loader(SQL_DIR, database=config.database, variant=variant)
    load_seconds = perf_counter() - started
    started = perf_counter()
    builder = build_q3_count_lp_inputs if is_count else build_q3_lp_inputs
    matrix, bounds = builder(rows)
    build_seconds = perf_counter() - started
    true_units = truth if is_count else to_integer_units(truth)
    # Q3 的行权重之和独立核对 SQL 真值；不影响阈值或隐私预算。
    if sum(upper for _, upper in bounds) != true_units:
        raise ValueError("SQL 真值与 LP 原始贡献总和不一致")
    public_metadata = asdict(public_bounds)
    public_metadata["max_line_contribution"] = str(public_bounds.max_line_contribution)
    metadata = {
        "query_id": "q3", "query_variant": variant, "aggregation": aggregation,
        "scale_factor": config.scale_factor, "database": config.database,
        "protected_entity": "customer", "unit_scale": 1 if is_count else MONEY_SCALE,
        "value_unit": "count" if is_count else "money", "true_units": true_units,
        "public_bounds": public_metadata, "sensitivity_units": sensitivity,
        "matching_rows": len(rows), "contributing_customers": matrix.shape[0],
        "matrix": {
            "format": "csr", "shape": list(matrix.shape), "nnz": matrix.nnz,
            "storage_bytes": matrix.data.nbytes + matrix.indices.nbytes + matrix.indptr.nbytes,
            "dense_equivalent_bytes": matrix.shape[0] * matrix.shape[1] * 8,
        },
        "sql_sha256": {path.name: sha256(path.read_bytes()).hexdigest() for path in (scalar_path, detail_path)},
    }
    if is_count:
        metadata["true_count"] = truth
    else:
        metadata.update(true_revenue=str(truth), money_scale=MONEY_SCALE)
    return PreparedQuery(matrix, bounds, thresholds, true_units, metadata, {
        "domain_check_seconds": domain_seconds, "load_seconds": load_seconds,
        "build_lp_inputs_seconds": build_seconds,
    })
