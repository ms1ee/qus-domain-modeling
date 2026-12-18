"""Statistical analysis: outlier detection, descriptive statistics, distributions and correlations."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from data_io import NUMERIC_TYPE, infer_column_type

OUTLIER_METHODS = ("iqr", "zscore")
CORRELATION_METHODS = ("pearson", "spearman")
DISTRIBUTION_METHODS = ("width", "frequency")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_number(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _py(value: Any) -> Any:
    """Convert numpy scalars to native Python types."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """Return (lower, upper) IQR fence: Q1 - 1.5*IQR and Q3 + 1.5*IQR."""
    numeric = _to_number(series).dropna()
    if numeric.empty:
        raise ValueError("该字段没有可用的数值数据。")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score normalization using the sample standard deviation (ddof=1)."""
    numeric = _to_number(series)
    valid = numeric.dropna()
    if len(valid) < 2:
        raise ValueError("计算 Z-score 至少需要 2 个有效数值。")
    mean = float(valid.mean())
    std = float(valid.std(ddof=1))
    if std == 0 or np.isnan(std):
        return pd.Series(np.where(numeric.notna(), 0.0, np.nan), index=numeric.index)
    return (numeric - mean) / std


def outlier_mask(df: pd.DataFrame, column: str, method: str = "iqr",
                 threshold: float = 3.0) -> pd.Series:
    """Boolean mask of outliers for a numerical column."""
    _check_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    numeric = _to_number(df[column])
    if method == "iqr":
        lower, upper = iqr_bounds(numeric)
        mask = (numeric < lower) | (numeric > upper)
    else:
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mask = zscore_series(numeric).abs() > threshold
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR fences."""
    mask = outlier_mask(df, column, method="iqr")
    return df.loc[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """Return the rows of df whose absolute Z-score exceeds threshold."""
    mask = outlier_mask(df, column, method="zscore", threshold=threshold)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column keys: counts (value -> frequency count), frequencies (value -> ratio in [0, 1]),
    mode (the single most frequent value; a list only when several values tie for the top count),
    unique_count (number of distinct non-missing values).
    """
    _check_column(df, column)
    series = df[column]
    if infer_column_type(series) == NUMERIC_TYPE:
        numeric = _to_number(series).dropna()
        if numeric.empty:
            raise ValueError("该字段没有可用的数值数据。")
        return {
            "mean": float(numeric.mean()),
            "median": float(numeric.median()),
            "std": float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0,
            "range": float(numeric.max() - numeric.min()),
            "quartiles": {
                "25%": float(numeric.quantile(0.25)),
                "75%": float(numeric.quantile(0.75)),
            },
        }

    valid = series.dropna()
    if valid.empty:
        raise ValueError("该字段没有可用的数据。")
    counts_series = valid.value_counts(sort=True)
    total = int(counts_series.sum())
    counts = {_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {_py(k): int(v) / total for k, v in counts_series.items()}
    max_count = counts_series.max()
    modes = [_py(k) for k, v in counts_series.items() if v == max_count]
    mode_value: Any = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": int(counts_series.size),
    }


def get_frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                               method: str = "width") -> pd.DataFrame:
    """Frequency distribution table with equal-width or equal-frequency bins."""
    _check_column(df, column)
    if method not in DISTRIBUTION_METHODS:
        raise ValueError(f"不支持的分箱方法：{method}")
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    numeric = _to_number(df[column]).dropna()
    if numeric.empty:
        raise ValueError("该字段没有可用的数值数据。")
    if method == "width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    counts = pd.Series(categories).value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": [int(v) for v in counts.values],
        "频率": [(int(v) / total) if total else 0.0 for v in counts.values],
        "累计频数": [int(v) for v in cumulative.values],
        "累计频率": [(int(v) / total) if total else 0.0 for v in cumulative.values],
    })
    return result


def get_correlation_matrix(df: pd.DataFrame, columns: Sequence[str],
                           method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix of numerical columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("至少选择两个数值字段计算相关系数。")
    data = {}
    for col in columns:
        _check_column(df, col)
        data[col] = _to_number(df[col])
    frame = pd.DataFrame(data)
    return frame.corr(method=method)
