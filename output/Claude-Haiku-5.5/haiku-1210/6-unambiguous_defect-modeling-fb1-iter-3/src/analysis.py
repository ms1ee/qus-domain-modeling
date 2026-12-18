"""Statistical analysis functions: descriptive statistics, outlier detection,
frequency distributions and correlation analysis."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

IQR_MULTIPLIER = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")
MIN_BINS = 2
MAX_BINS = 100


def require_column(df: pd.DataFrame, column: str) -> None:
    """Raise KeyError when the column does not exist in the DataFrame."""
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def to_numeric(series: pd.Series) -> pd.Series:
    """Convert a series to numbers; values that cannot be converted become NaN."""
    cleaned = series.map(lambda v: v.strip() if isinstance(v, str) else v)
    return pd.to_numeric(cleaned, errors="coerce")


def is_numeric_column(series: pd.Series) -> bool:
    """Return True when the column is numerical (numeric dtype or all non-null values numeric)."""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty:
        return False
    return bool(to_numeric(non_null).notna().all())


def iqr_bounds(series: pd.Series, multiplier: float = IQR_MULTIPLIER) -> Tuple[float, float]:
    """Return the lower and upper IQR fences of a numerical series."""
    values = to_numeric(series).dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value lies outside the IQR fences of the column."""
    require_column(df, column)
    values = to_numeric(df[column])
    lower, upper = iqr_bounds(values)
    mask = (values < lower) | (values > upper)
    return df.loc[mask.to_numpy()].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """Return the Z-score standardised values (sample standard deviation, ddof=1)."""
    values = to_numeric(series)
    valid = values.dropna()
    if len(valid) < 2:
        std = 0.0
    else:
        std = float(valid.std(ddof=1))
    mean = float(valid.mean()) if len(valid) else 0.0
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.isna(), np.nan, 0.0), index=series.index, dtype=float)
    return (values - mean) / std


def detect_outliers_zscore(df: pd.DataFrame, column: str,
                           threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Return the rows whose absolute Z-score exceeds the threshold."""
    require_column(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    z = zscore_series(df[column])
    mask = z.abs() > threshold
    return df.loc[mask.to_numpy()].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies (ratio of total), mode (single most
    frequent value; ties resolved by first appearance), unique_count.
    """
    require_column(df, column)
    series = df[column]
    if is_numeric_column(series):
        values = to_numeric(series).dropna()
        if values.empty:
            raise ValueError("该字段没有可用的数值数据")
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

    non_null = series.dropna()
    if non_null.empty:
        raise ValueError("该字段没有可用的非空数据")

    # Count occurrences while preserving first-appearance order.
    counts: Dict[Any, int] = {}
    for value in non_null:
        counts[value] = counts.get(value, 0) + 1
    total = sum(counts.values())
    counts_dict = {k: int(v) for k, v in counts.items()}
    frequencies = {k: float(v) / total for k, v in counts.items()}
    mode_value = max(counts, key=lambda k: counts[k])  # first maximum wins
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode_value,
        "unique_count": len(counts),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table of a numerical field.

    method: "equal_width" (equal-width bins) or "equal_frequency" (quantile bins).
    """
    require_column(df, column)
    method_key = str(method).strip().lower()
    if method_key not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方法: {method}")
    if not isinstance(bins, int) or bins < MIN_BINS or bins > MAX_BINS:
        raise ValueError(f"分箱数量必须是 {MIN_BINS} 到 {MAX_BINS} 之间的整数")
    values = to_numeric(df[column]).dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据")

    if method_key == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts(sort=False)
    count_values = counts.to_numpy().astype(int)
    total = int(count_values.sum())
    relative = count_values / total if total else count_values.astype(float)
    return pd.DataFrame({
        "interval": [str(interval) for interval in counts.index],
        "count": count_values,
        "relative_frequency": relative,
        "cumulative_count": np.cumsum(count_values),
    })


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str],
                       method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix between numerical fields (pearson or spearman)."""
    method_key = str(method).strip().lower()
    if method_key not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要选择 2 个数值字段")
    for col in columns:
        require_column(df, col)
        if not is_numeric_column(df[col]):
            raise ValueError(f"字段 {col} 不是数值字段")
    numeric = pd.DataFrame({col: to_numeric(df[col]) for col in columns})
    return numeric.corr(method=method_key)
