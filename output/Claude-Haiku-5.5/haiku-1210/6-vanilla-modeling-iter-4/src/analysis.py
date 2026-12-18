"""Statistical analysis: outlier detection, descriptive statistics, distribution and correlation."""
from __future__ import annotations

from typing import Dict

import pandas as pd

from utils import is_numeric_series

IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")


def _get_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    series = df[column]
    if not is_numeric_series(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return series


def iqr_bounds(df: pd.DataFrame, column: str) -> Dict[str, float]:
    """Quartiles and IQR fences: keys q1, q3, iqr, lower, upper."""
    series = _get_numeric(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - IQR_MULTIPLIER * iqr,
        "upper": q3 + IQR_MULTIPLIER * iqr,
    }


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the outlier rows of df using the IQR algorithm."""
    bounds = iqr_bounds(df, column)
    values = _get_numeric(df, column)
    mask = ((values < bounds["lower"]) | (values > bounds["upper"])).fillna(False).astype(bool)
    return df[mask].copy()


def zscore_bounds(df: pd.DataFrame, column: str, threshold: float) -> Dict[str, float]:
    """Mean/std and bounds mean +/- threshold*std."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    series = _get_numeric(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    mean = float(series.mean())
    std = float(series.std()) if len(series) > 1 else 0.0
    if pd.isna(std):
        std = 0.0
    return {"mean": mean, "std": std,
            "lower": mean - threshold * std, "upper": mean + threshold * std}


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Return rows whose absolute Z-score exceeds threshold."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    series = _get_numeric(df, column)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        return df.iloc[0:0].copy()
    z = (series - mean) / std
    return df[z.abs() > threshold].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Numerical column -> mean, median, std, range, quartiles.
    Categorical column -> counts, frequencies, mode, unique_count.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    series = df[column]
    if is_numeric_series(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值。")
        std = values.std()
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(std) if pd.notna(std) else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 没有有效值。")
    counts = valid.value_counts()
    total = int(counts.sum())
    return {
        "counts": {k: int(v) for k, v in counts.items()},
        "frequencies": {k: float(v) / total for k, v in counts.items()},
        "mode": counts.index[0],
        "unique_count": int(counts.shape[0]),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width",
                           bin_count: int = 10) -> pd.DataFrame:
    """Frequency table. method: 'width' (equal-width) or 'frequency' (equal-frequency)."""
    series = _get_numeric(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    if bin_count < 2:
        raise ValueError("分箱数量至少为 2。")
    if method == "width":
        categories = pd.cut(series, bins=bin_count, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(series, q=bin_count, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间": str(interval),
            "下限": float(interval.left),
            "上限": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "下限", "上限", "频数", "频率"])


def _numeric_columns(df: pd.DataFrame) -> list:
    return [c for c in df.columns if is_numeric_series(df[c])]


def _check_method(method: str) -> str:
    method = method.lower()
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    return method


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    method = _check_method(method)
    numeric = _numeric_columns(df)
    if len(numeric) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    corr = df[numeric].corr(method=method)
    return corr


def correlation_coefficient(df: pd.DataFrame, column_a: str, column_b: str,
                            method: str = "pearson") -> float:
    method = _check_method(method)
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段。")
    _get_numeric(df, column_a)
    _get_numeric(df, column_b)
    pair = df[[column_a, column_b]].dropna()
    if len(pair) < 2:
        raise ValueError("有效数据不足，无法计算相关系数。")
    value = pair[column_a].astype(float).corr(pair[column_b].astype(float), method=method)
    if pd.isna(value):
        raise ValueError("相关系数无法计算（可能某字段为常数）。")
    return float(value)
