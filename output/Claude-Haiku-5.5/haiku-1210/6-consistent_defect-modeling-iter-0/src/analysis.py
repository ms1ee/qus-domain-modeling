"""统计分析：描述性统计、异常值检测、分布分析与相关性分析。"""

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

CATEGORY_THRESHOLD = 10       # 唯一值个数大于该值的数值字段才视为数值字段
IQR_MULTIPLIER = 1.5
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


class AnalysisError(ValueError):
    """分析参数或字段不合法。"""


def _native(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def is_numeric_column(series):
    """是否为数值型（排除布尔型）。"""
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def is_numerical_column(series):
    """数值字段：数值型且唯一值个数多于 10 个。"""
    return is_numeric_column(series) and int(series.nunique(dropna=True)) > CATEGORY_THRESHOLD


def numeric_columns(df):
    """返回 DataFrame 中的数值型字段名称列表。"""
    return [str(c) for c in df.columns if is_numeric_column(df[c])]


def _check_column(df, column):
    if column not in df.columns:
        raise AnalysisError(f"字段 '{column}' 不存在。")


def _numeric_values(df, column):
    _check_column(df, column)
    if not is_numeric_column(df[column]):
        raise AnalysisError(f"字段 '{column}' 不是数值型字段。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise AnalysisError(f"字段 '{column}' 没有有效数值。")
    return values


# ---------------------------------------------------------------- 异常值

def iqr_bounds(series):
    """计算 IQR 上下界。"""
    values = series.dropna().astype(float)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def iqr_outlier_mask(series):
    """IQR 方法的异常值布尔掩码。"""
    values = series.astype(float)
    lower, upper = iqr_bounds(series)
    return ((values < lower) | (values > upper)).astype(bool)


def zscore_normalize(series):
    """Z-score 标准化：(x - 均值) / 总体标准差。标准差为 0 时返回去均值结果。"""
    values = series.astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return values - mean
    return (values - mean) / std


def zscore_outlier_mask(series, threshold):
    """Z-score 方法的异常值布尔掩码（|z| > threshold）。"""
    if threshold <= 0:
        raise AnalysisError("Z-score 阈值必须大于 0。")
    z_values = zscore_normalize(series)
    return (z_values.abs() > threshold).astype(bool)


def detect_outliers_iqr(df, column):
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    _numeric_values(df, column)
    mask = iqr_outlier_mask(df[column])
    return df.loc[mask].copy()


def detect_outliers_zscore(df, column, threshold):
    """使用 Z-score 算法识别异常值，返回异常值所在的行。"""
    _numeric_values(df, column)
    mask = zscore_outlier_mask(df[column], threshold)
    return df.loc[mask].copy()


# ---------------------------------------------------------------- 描述性统计

def get_descriptive_stats(df, column):
    """计算字段描述性统计。

    数值字段返回 mean/median/std/range/quartiles；
    其他字段（分类或文本）返回 counts/frequencies/mode/unique_count。
    """
    _check_column(df, column)
    series = df[column]
    if is_numerical_column(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise AnalysisError(f"字段 '{column}' 没有有效数值。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    values = series.dropna()
    total = len(values)
    counts_series = values.value_counts()
    counts = {_native(k): int(v) for k, v in counts_series.items()}
    frequencies = {_native(k): (int(v) / total if total else 0.0) for k, v in counts_series.items()}
    mode = _native(counts_series.index[0]) if not counts_series.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


# ---------------------------------------------------------------- 分布分析

def frequency_distribution(df, column, method="equal_width", bins=10):
    """生成数值字段频数分布表，支持等宽/等频分箱。"""
    if method not in BINNING_METHODS:
        raise AnalysisError("分箱方法无效，可选：equal_width（等宽）或 equal_frequency（等频）。")
    if bins < 1:
        raise AnalysisError("分箱数量必须大于 0。")
    values = _numeric_values(df, column)
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间下界": float(interval.left),
            "区间上界": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
            "累计频数": cumulative,
        })
    return pd.DataFrame(rows, columns=["区间下界", "区间上界", "频数", "频率", "累计频数"])


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise AnalysisError("相关系数方法无效，可选：pearson 或 spearman。")
    if len(columns) < 2:
        raise AnalysisError("计算相关系数至少需要两个数值字段。")
    for column in columns:
        if not is_numeric_column(df[column]):
            raise AnalysisError(f"字段 '{column}' 不是数值型字段。")
    return df[list(columns)].astype(float).corr(method=method)


def correlation_coefficient(df, column_a, column_b, method="pearson"):
    """计算两个数值字段的相关系数（成对删除缺失值）。"""
    if method not in CORRELATION_METHODS:
        raise AnalysisError("相关系数方法无效，可选：pearson 或 spearman。")
    _numeric_values(df, column_a)
    _numeric_values(df, column_b)
    pair = df[[column_a, column_b]].dropna().astype(float)
    if len(pair) < 3:
        raise AnalysisError("有效样本不足 3 个，无法计算相关系数。")
    return float(pair[column_a].corr(pair[column_b], method=method))
