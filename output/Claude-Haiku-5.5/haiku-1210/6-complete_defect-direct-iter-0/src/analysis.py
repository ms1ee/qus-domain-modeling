"""统计分析与异常检测模块。"""

import numpy as np
import pandas as pd

from .data_io import as_numeric

CORRELATION_METHODS = ("pearson", "spearman")
DISTRIBUTION_METHODS = ("width", "frequency")


def numeric_column(df, column):
    """返回指定字段的数值序列（float 类型），非数值字段抛出 ValueError。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = as_numeric(df[column])
    if series is None:
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return series.astype(float)


def iqr_bounds(series):
    """计算 IQR 统计量，返回 (Q1, Q3, 下界, 上界)。"""
    valid = series.dropna()
    if valid.empty:
        raise ValueError("字段无有效数值。")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    series = numeric_column(df, column)
    _, _, lower, upper = iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df[mask.values].copy()


def _py_value(value):
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, pd.Timestamp):
        return str(value)
    return value


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回 mean、median、std、range、quartiles；
    分类字段返回 counts、frequencies、mode、unique_count。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    numeric = as_numeric(df[column])
    if numeric is not None:
        values = numeric.dropna().astype(float)
        if values.empty:
            raise ValueError("字段无有效数值，无法计算统计量。")
        q25 = float(values.quantile(0.25))
        q75 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q25, "75%": q75},
        }
    values = df[column].dropna()
    if values.empty:
        raise ValueError("字段无有效取值，无法统计。")
    counts_series = values.value_counts()
    total = int(counts_series.sum())
    counts = {_py_value(k): int(v) for k, v in counts_series.items()}
    frequencies = {_py_value(k): float(v) / total for k, v in counts_series.items()}
    mode_values = values.mode()
    mode = _py_value(mode_values.iloc[0]) if not mode_values.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """数值字段频数分布表，支持等宽分箱(width)与等频分箱(frequency)。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    series = numeric_column(df, column).dropna()
    if series.empty:
        raise ValueError("字段无有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": float(count) / total if total else 0.0,
            "累计频数": cumulative,
            "累计频率": float(cumulative) / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数", "累计频率"])


def correlation_matrix(df, columns, method="pearson"):
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    data = pd.DataFrame({column: numeric_column(df, column) for column in columns})
    return data.corr(method=method)
