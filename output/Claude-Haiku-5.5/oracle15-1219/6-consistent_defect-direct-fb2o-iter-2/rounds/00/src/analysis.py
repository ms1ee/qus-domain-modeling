"""Statistical analysis utilities: outliers, descriptive statistics, distributions, correlation."""

from __future__ import annotations

import numpy as np
import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

CATEGORY_THRESHOLD = 10
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def is_numeric_column(series: pd.Series) -> bool:
    """True for numeric (non-boolean) columns."""
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def is_numerical_field(series: pd.Series) -> bool:
    """Numeric fields with more than 10 distinct values are numerical fields; otherwise categorical."""
    return is_numeric_column(series) and series.dropna().nunique() > CATEGORY_THRESHOLD


def ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def ensure_numeric(df: pd.DataFrame, column) -> None:
    ensure_column(df, column)
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值类型，无法进行该操作")


def iqr_bounds(series: pd.Series):
    """Return (lower_bound, upper_bound, q1, q3) using the 1.5*IQR rule."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("没有可用于计算的有效数值")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr, q1, q3


def detect_outlier_mask(df: pd.DataFrame, column) -> pd.Series:
    """Boolean mask marking IQR outliers in a numerical column."""
    ensure_numeric(df, column)
    series = df[column]
    lower, upper, _, _ = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = detect_outlier_mask(df, column)
    return df.loc[mask].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score normalization: (x - mean) / std. Returns zeros when std is 0."""
    values = pd.to_numeric(series, errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.isna(), np.nan, 0.0), index=series.index)
    return (values - mean) / std


def _py(value):
    """Convert numpy scalars to native python objects."""
    return value.item() if isinstance(value, np.generic) else value


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """Descriptive statistics.

    Numerical column: keys mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column: keys counts, frequencies, mode, unique_count.
    """
    ensure_column(df, column)
    series = df[column]
    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 没有有效数据")

    if is_numerical_field(series):
        values = valid.astype(float)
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

    counts = valid.value_counts()
    total = int(counts.sum())
    modes = valid.mode()
    return {
        "counts": {_py(k): int(v) for k, v in counts.items()},
        "frequencies": {_py(k): float(v) / total for k, v in counts.items()},
        "mode": _py(modes.iloc[0]) if not modes.empty else None,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(series: pd.Series, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """Frequency distribution table for a numerical series.

    method: "width" (equal-width bins) or "frequency" (equal-frequency bins).
    """
    if not is_numeric_column(series):
        raise ValueError("频数分布仅适用于数值字段")
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if bins < 2:
        raise ValueError("分箱数至少为 2")
    values = series.dropna().astype(float)
    if values.empty:
        raise ValueError("没有可用于分箱的有效数值")

    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequencies = counts.values / total if total else np.zeros(len(counts))
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": frequencies,
    })
    table["累计频率"] = table["频率"].cumsum()
    return table


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numerical columns."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要选择两个数值字段")
    for column in columns:
        ensure_numeric(df, column)
    return df[columns].astype(float).corr(method=method)
