"""基于 IQR（四分位距）的异常值检测。"""
from src.analysis._common import ensure_numeric_column


def iqr_bounds(series, factor=1.5):
    """计算 IQR 异常值边界。

    返回 (Q1, Q3, 下界, 上界)。
    """
    clean = series.dropna()
    if clean.empty:
        raise ValueError("字段没有有效数值，无法计算 IQR。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - factor * iqr, q3 + factor * iqr


def outlier_mask(df, column, factor=1.5):
    """返回布尔序列，True 表示该行为异常值。"""
    ensure_numeric_column(df, column)
    _, _, lower, upper = iqr_bounds(df[column], factor)
    series = df[column]
    return ((series < lower) | (series > upper)).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段中的异常值，返回异常行组成的 DataFrame。"""
    mask = outlier_mask(df, column)
    return df[mask]
