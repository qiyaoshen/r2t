"""根据保存的 Q3 报告比较公开区间裁剪前后的误差。"""
from decimal import Decimal

from r2t.experiments.metrics import summarize_errors
from r2t.queries.tpch import MONEY_SCALE, lineitem_capacity
from r2t.queries.q3.domain import Q3PublicBounds, q3_answer_upper_bound
from r2t.core.mechanism import clip_to_public_range


def compare_report(report: dict) -> dict:
    """仅从原报告保存的公开配置推导上限，真实答案只用于误差验证。"""
    if report.get("query_id", "q3") != "q3":
        raise ValueError("当前区间裁剪比较只支持 Q3")
    # 最早的 SUM 报告仅用 money_scale 标记金额单位。
    aggregation = report.get("aggregation", "sum")
    if aggregation not in ("sum", "count"):
        raise ValueError(f"不支持的 Q3 聚合类型 {aggregation!r}")
    saved_bounds = report["public_bounds"]
    bounds = Q3PublicBounds(
        max_orders=saved_bounds["max_orders"],
        max_lines_per_order=saved_bounds["max_lines_per_order"],
        max_line_contribution=Decimal(saved_bounds["max_line_contribution"]),
    )
    if aggregation == "sum":
        unit_scale, value_unit = MONEY_SCALE, "money"
        if report.get("money_scale") != MONEY_SCALE:
            raise ValueError("原报告的金额单位与当前实现不同")
        upper = q3_answer_upper_bound(bounds)
    else:
        unit_scale, value_unit = 1, "count"
        # Q3 两次主外键连接后，每条明细至多出现一次。
        upper = lineitem_capacity(bounds)
    if report.get("unit_scale", unit_scale) != unit_scale or report.get("value_unit", value_unit) != value_unit:
        raise ValueError(f"报告单位与聚合类型 {aggregation} 不一致")

    truth = report["true_units"]
    if not 0 < truth <= upper:
        raise ValueError("内部核对失败：真实答案必须为正且位于公开范围内")

    comparisons = []
    for experiment in report["experiments"]:
        raw = experiment["answers_units"]
        raw_summary = summarize_errors(raw, truth)
        if raw_summary != experiment["summary"]:
            raise ValueError("原报告的统计值与逐次输出不一致")
        clipped = [clip_to_public_range(answer, upper) for answer in raw]
        # 原样本逐一对应，验证误差没有增大；不筛除任何运行。
        if any(abs(after - truth) > abs(before - truth)
               for before, after in zip(raw, clipped, strict=True)):
            raise AssertionError("公开范围裁剪不应增大绝对误差")
        comparisons.append({
            "epsilon": experiment["epsilon"],
            "changed_count": sum(before != after for before, after in zip(raw, clipped, strict=True)),
            "raw_summary": raw_summary,
            "clipped_summary": summarize_errors(clipped, truth),
            "raw_answers_units": raw,
            "clipped_answers_units": clipped,
        })
    result = {
        "purpose": "Internal paired comparison; optional public-range postprocessing, not original R2T",
        "query_id": "q3", "query_variant": report.get("query_variant", "filtered"),
        "source_scale_factor": report.get("scale_factor"),
        "source_database": report.get("database"),
        "public_bounds": saved_bounds, "aggregation": aggregation,
        "unit_scale": unit_scale, "value_unit": value_unit,
        "answer_upper_bound_units": upper,
        "true_units": truth, "beta": report["beta"],
        "thresholds_units": report["thresholds_units"],
        "comparisons": comparisons,
    }
    if aggregation == "sum":
        result["money_scale"] = MONEY_SCALE
    return result
