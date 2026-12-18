"""Statistical analysis: descriptive statistics, outliers, distributions, correlation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

CATEGORICAL_MAX_DISTINCT = 10
IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_MODES = ("mark", "replace")


@dataclass
class CorrelationResult:
    method: str
    coefficient: float
    field_a: str
    field_b: str


def is_numeric_series(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_numerical_field(series: pd.Series) -> bool:
    """Numerical field: numeric type with more than 10 distinct values."""
    return is_numeric_series(series) and int(series.nunique(dropna=True)) > CATEGORICAL_MAX_DISTINCT


def numeric_columns(df: pd.DataFrame) -> list[Any]:
    return [column for column in df.columns if is_numeric_series(df[column])]


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _check_numeric(df: pd.DataFrame, column: Any) -> None:
    _check_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，无法执行该分析。")


def _check_method(method: str) -> None:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法应为 pearson 或 spearman。")


def _py(value: Any) -> Any:
    return value.item() if hasattr(value, "item") else value


def iqr_bounds(df: pd.DataFrame, column: Any) -> tuple[float, float, float, float]:
    """Return (Q1, Q3, lower bound, upper bound) based on the IQR rule."""
    _check_numeric(df, column)
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value lies outside the IQR bounds."""
    _, _, lower, upper = iqr_bounds(df, column)
    series = df[column].astype(float)
    mask = series.notna() & ((series < lower) | (series > upper))
    return df.loc[mask].copy()


def zscore_series(df: pd.DataFrame, column: Any) -> pd.Series:
    """Z-score normalization using the population standard deviation (ddof=0)."""
    _check_numeric(df, column)
    series = df[column].astype(float)
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        return series * 0.0
    return (series - series.mean()) / std


def zscore_normalize(df: pd.DataFrame, column: Any) -> pd.Series:
    return zscore_series(df, column)


def handle_outliers(df: pd.DataFrame, column: Any, method: str, mode: str,
                    threshold: float | None = None) -> tuple[pd.DataFrame, int]:
    """Detect outliers with IQR or Z-score, then mark them or replace them with boundary values.

    Returns (new DataFrame, number of outliers detected).
    """
    _check_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法应为 iqr 或 zscore。")
    if mode not in OUTLIER_MODES:
        raise ValueError("异常值处理方式应为 mark 或 replace。")

    series = df[column].astype(float)
    if method == "iqr":
        _, _, lower, upper = iqr_bounds(df, column)
        mask = series.notna() & ((series < lower) | (series > upper))
    else:
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score 阈值必须为大于 0 的数字。")
        z_values = zscore_series(df, column)
        mask = z_values.abs() > threshold
        mean = series.mean()
        std = series.std(ddof=0)
        lower = mean - threshold * std
        upper = mean + threshold * std

    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = mask.astype(bool)
    else:
        result[column] = series.clip(lower=lower, upper=upper)
    return result, int(mask.sum())


def get_descriptive_stats(df: pd.DataFrame, column: Any) -> dict:
    """Descriptive statistics.

    Numerical column: keys "mean", "median", "std", "range", "quartiles" (dict with "25%", "75%").
    Categorical column: keys "counts", "frequencies", "mode", "unique_count".
    """
    _check_column(df, column)
    series = df[column]

    if is_numerical_field(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值，无法计算描述性统计。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    non_null = series.dropna()
    total = int(len(non_null))
    value_counts = non_null.value_counts(dropna=True)
    counts = {_py(key): int(count) for key, count in value_counts.items()}
    frequencies = {key: (count / total if total else 0.0) for key, count in counts.items()}
    mode = str(_py(value_counts.index[0])) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df: pd.DataFrame, column: Any, method: str = "width",
                           bin_count: int = 10) -> pd.DataFrame:
    """Frequency distribution table with equal-width ("width") or equal-frequency ("frequency") bins."""
    _check_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式应为 width（等宽）或 frequency（等频）。")
    if isinstance(bin_count, bool) or not isinstance(bin_count, int) or bin_count < 2:
        raise ValueError("分箱数必须为不小于 2 的整数。")

    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")

    if method == "width":
        categories = pd.cut(values, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bin_count, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下界": float(interval.left),
            "区间上界": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下界", "区间上界", "频数", "频率"])


def calculate_correlation(df: pd.DataFrame, column_a: Any, column_b: Any,
                          method: str = "pearson") -> CorrelationResult:
    _check_method(method)
    _check_numeric(df, column_a)
    _check_numeric(df, column_b)
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段。")
    pair = df[[column_a, column_b]].dropna()
    if len(pair) < 2:
        raise ValueError("有效记录不足两条，无法计算相关系数。")
    coefficient = float(pair[column_a].astype(float).corr(pair[column_b].astype(float), method=method))
    return CorrelationResult(method=method, coefficient=coefficient,
                             field_a=str(column_a), field_b=str(column_b))


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    _check_method(method)
    columns = numeric_columns(df)
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关矩阵。")
    return df[columns].astype(float).corr(method=method)
