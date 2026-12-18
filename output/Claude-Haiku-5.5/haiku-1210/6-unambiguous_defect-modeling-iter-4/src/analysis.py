"""统计分析模块：异常值检测、Z-score 标准化、描述性统计、频数分布与相关分析。"""

import numpy as np
import pandas as pd

from data_processor import NUMERIC, classify_column

IQR_K = 1.5
ZSCORE_THRESHOLD = 3.0
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING = ("mark", "remove", "median", "cap")
BINNING_METHODS = ("equal_width", "equal_frequency")
CORR_METHODS = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _numeric(df, column):
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def iqr_bounds(df, column, k=IQR_K):
    """计算 IQR 异常值边界 [Q1 - k*IQR, Q3 + k*IQR]。"""
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def zscore_series(df, column):
    """计算 Z-score 标准化值（样本标准差）。标准差为 0 时结果全部为 0。"""
    s = _numeric(df, column)
    std = s.std(ddof=1)
    mean = s.mean()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(s.notna(), 0.0, np.nan), index=s.index)
    return (s - mean) / std


def _bounds(df, column, method, threshold):
    if method == "iqr":
        return iqr_bounds(df, column, threshold)
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    if pd.isna(std) or std == 0:
        return float("-inf"), float("inf")
    return mean - threshold * std, mean + threshold * std


def detect_outliers_iqr(df, column):
    """IQR 算法检测数值字段异常值，返回异常记录。"""
    lower, upper = iqr_bounds(df, column)
    s = _numeric(df, column)
    mask = ((s < lower) | (s > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def handle_outliers(df, column, method="iqr", handling="mark", threshold=None):
    """异常值处理。

    method: iqr / zscore
    handling: mark（新增标记列）/ remove（删除）/ median（中位数替换）/ cap（边界截断）
    返回 (处理后的 DataFrame, 异常值数量)
    """
    _check_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值检测方法: {method}")
    if handling not in OUTLIER_HANDLING:
        raise ValueError(f"不支持的异常值处理方式: {handling}")
    if threshold is None:
        threshold = IQR_K if method == "iqr" else ZSCORE_THRESHOLD
    if threshold <= 0:
        raise ValueError("阈值必须为正数。")

    lower, upper = _bounds(df, column, method, threshold)
    s = _numeric(df, column)
    mask = ((s < lower) | (s > upper)).fillna(False).astype(bool)
    count = int(mask.sum())

    out = df.copy()
    if handling == "mark":
        out[f"{column}_is_outlier"] = mask.values
    elif handling == "remove":
        out = out.loc[~mask].reset_index(drop=True)
    elif handling == "median":
        median = s[~mask].median()
        out[column] = s.where(~mask, median)
    else:
        out[column] = s.clip(lower, upper)
    return out, count


def get_descriptive_stats(df, column):
    """描述性统计。

    数值字段返回 keys: mean, median, std(样本标准差), range, quartiles{"25%","75%"}
    分类字段返回 keys: counts, frequencies(比率), mode(众数列表), unique_count
    """
    _check_column(df, column)
    series = df[column]
    if classify_column(series) == NUMERIC:
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效的数值数据。")
        std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    texts = series.dropna().astype(str)
    if texts.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    counts = texts.value_counts()
    total = int(counts.sum())
    count_dict = {str(k): int(v) for k, v in counts.items()}
    freq_dict = {k: v / total for k, v in count_dict.items()}
    top = max(count_dict.values())
    modes = sorted(k for k, v in count_dict.items() if v == top)
    return {
        "counts": count_dict,
        "frequencies": freq_dict,
        "mode": modes,
        "unique_count": len(count_dict),
    }


def frequency_distribution(df, column, method="equal_width", bins=10):
    """数值字段频数分布表（等宽/等频分箱）。"""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方法: {method}")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须为不小于 2 的整数。")
    values = _numeric(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "interval": counts.index.astype(str),
        "count": counts.values.astype(int),
    })
    table["ratio"] = table["count"] / total
    table["cumulative_count"] = table["count"].cumsum()
    table["cumulative_ratio"] = table["cumulative_count"] / total
    return table


def correlation_matrix(df, columns, method="pearson"):
    """计算多个数值字段之间的相关系数矩阵（pearson / spearman）。"""
    if method not in CORR_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关分析至少需要选择 2 个字段。")
    data = pd.DataFrame({c: _numeric(df, c) for c in columns})
    return data.corr(method=method)


def correlation_pair(df, column_a, column_b, method="pearson"):
    """计算两个字段之间的相关系数。"""
    matrix = correlation_matrix(df, [column_a, column_b], method)
    return float(matrix.iloc[0, 1])
