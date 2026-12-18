"""Statistical analysis: outlier detection, descriptive statistics, distributions and correlation."""
from __future__ import annotations

import numpy as np
import pandas as pd

from field_utils import (DATA_NUMERICAL, infer_data_type, normalize_missing,
                         resolve_stat_kind, to_numeric_series)

IQR_MULTIPLIER = 1.5
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def check_column(df, column) -> None:
    """Validate that df is a DataFrame that contains column."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("数据必须是 DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def numeric_values(df, column) -> pd.Series:
    """Return the non-null numeric values of a column."""
    check_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 不包含有效的数值数据。")
    return values


def iqr_bounds(values: pd.Series, multiplier: float = IQR_MULTIPLIER):
    """Return the (lower, upper) IQR fence of a numeric series."""
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def zscore_bounds(values: pd.Series, threshold: float):
    """Return the (lower, upper) bounds of mean +/- threshold * std."""
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return mean - threshold * std, mean + threshold * std


def _label(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """Return the rows whose value falls outside the IQR fences."""
    values = numeric_values(df, column)
    lower, upper = iqr_bounds(values)
    numeric = to_numeric_series(df[column])
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def detect_outliers_zscore(df, column, threshold: float) -> pd.DataFrame:
    """Return the rows whose absolute z-score exceeds the threshold."""
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    values = numeric_values(df, column)
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    numeric = to_numeric_series(df[column])
    if std > 0:
        z = (numeric - mean) / std
    else:
        z = numeric * 0.0
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    return df.loc[mask].copy()


def _numerical_stats(df, column) -> dict:
    values = numeric_values(df, column)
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


def _categorical_stats(series: pd.Series, column) -> dict:
    non_null = normalize_missing(series).dropna()
    if non_null.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    counts = non_null.map(_label).value_counts()
    total = int(counts.sum())
    counts_dict = {str(k): int(v) for k, v in counts.items()}
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = next(iter(counts_dict))
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts_dict),
    }


def get_descriptive_stats(df, column) -> dict:
    """Descriptive statistics.

    Numerical columns always return the keys:
        mean, median, std, range, quartiles {"25%", "75%"}.
    Columns classified as categorical (numerical with at most 10 distinct
    values, text or date) return the keys:
        counts, frequencies (proportions), mode, unique_count.
    A numerical column with at most 10 distinct values returns both groups.
    """
    check_column(df, column)
    series = df[column]
    stats = {}
    is_numerical = infer_data_type(series) == DATA_NUMERICAL
    if is_numerical:
        stats.update(_numerical_stats(df, column))
    if not is_numerical or resolve_stat_kind(series) != "numerical":
        stats.update(_categorical_stats(series, column))
    return stats


def frequency_distribution(df, column, method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """Frequency table of a numerical field using equal-width or equal-frequency bins."""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方法仅支持 equal_width 或 equal_frequency。")
    if bin_count < 1:
        raise ValueError("分箱数必须为正整数。")
    values = numeric_values(df, column)
    if float(values.min()) == float(values.max()):
        raise ValueError("字段取值完全相同，无法进行分箱。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bin_count, duplicates="drop")
    counted = categories.value_counts(sort=False)
    rows = [
        {"lowerBound": round(float(interval.left), 4),
         "upperBound": round(float(interval.right), 4),
         "frequency": int(count)}
        for interval, count in counted.items()
    ]
    return pd.DataFrame(rows, columns=["lowerBound", "upperBound", "frequency"])


def correlation_matrix(df, method: str = "pearson", columns=None) -> pd.DataFrame:
    """Correlation matrix among numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        columns = [c for c in df.columns if infer_data_type(df[c]) == DATA_NUMERICAL]
    if len(columns) < 2:
        raise ValueError("相关分析至少需要两个数值字段。")
    numeric = pd.DataFrame({str(c): to_numeric_series(df[c]) for c in columns})
    return numeric.corr(method=method).round(4)


def correlation_pairs(matrix: pd.DataFrame) -> list:
    """Flatten the upper triangle of a correlation matrix into coefficient records."""
    pairs = []
    cols = list(matrix.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            pairs.append({
                "field1": cols[i],
                "field2": cols[j],
                "coefficient": float(matrix.iloc[i, j]),
            })
    return pairs
