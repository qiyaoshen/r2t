"""实验误差统计：输入必须使用相同单位，不读取数据库。"""
from math import isfinite
from statistics import mean, median

def summarize_errors(answers: list[float], true_value: float) -> dict:
    """输入须同单位；相对误差为 abs(answer-true)/true，返回比例而非百分数。

    零输出按精确的 0 判断，因为 R2T 显式与零取最大值。当前实验要求真实值
    大于零；真实值为零时相对误差无定义，不将它默认为零误差。
    """
    if not isfinite(true_value) or true_value <= 0:
        raise ValueError("相对误差要求真实答案为有限正数")
    if not answers:
        raise ValueError("至少需要一次运行结果")
    if any(not isfinite(value) or value < 0 for value in answers):
        raise ValueError("最终 R2T 答案必须为有限非负数")
    errors = [abs(value - true_value) / true_value for value in answers]
    zero_count = sum(value == 0 for value in answers)
    return {
        "num_runs": len(answers),
        "zero_count": zero_count,
        "zero_fraction": zero_count / len(answers),
        "mean_relative_error": mean(errors),
        "median_relative_error": median(errors),
    }


