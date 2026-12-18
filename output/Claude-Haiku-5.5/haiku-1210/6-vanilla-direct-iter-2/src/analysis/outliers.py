"""基于 IQR（四分位距）的异常值检测。"""

import pandas as pd


def to_numeric_series(df, column):
    """将字段转换为数值序列；字段不存在或没有可用数值时抛出异常。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    values = pd.to_numeric(df[column], errors="coerce")
    if values.dropna().empty:
        raise ValueError(f"字段 {column} 不是可用的数值字段。")
    return values


def iqr_bounds(values):
    """计算 IQR 异常边界：[Q1 - 1.5*IQR, Q3 + 1.5*IQR]。"""
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def outlier_mask(df, column):
    """返回布尔序列，True 表示该行为 IQR 异常值。"""
    values = to_numeric_series(df, column)
    lower, upper = iqr_bounds(values)
    return ((values < lower) | (values > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段的异常值，返回异常行组成的 DataFrame。"""
    mask = outlier_mask(df, column)
    return df[mask].copy()
