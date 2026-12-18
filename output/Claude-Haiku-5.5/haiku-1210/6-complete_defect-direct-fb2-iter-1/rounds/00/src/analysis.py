"""Outlier detection, normalization and statistical analysis."""
from typing import Dict, Optional, Sequence, Tuple, Any

import numpy as np
import pandas as pd

from src.data_processor import check_column, is_numeric_series

OUTLIER_STRATEGIES = ("median", "boundary", "null")
CORRELATION_METHODS = ("pearson", "spearman")
BIN_METHODS = ("width", "frequency")
IQR_MULTIPLIER = 1.5


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    check_column(df, column)
    series = df[column]
    if not is_numeric_series(series):
        raise ValueError(f"字段 '{column}' 不是数值型。")
    return series


def _py(value: Any) -> Any:
    """Convert numpy scalars to native Python values."""
    if isinstance(value, np.generic):
        return value.item()
    return value


# ---------------------------------------------------------------------------
# Outliers
# ---------------------------------------------------------------------------

def iqr_bounds(df, column) -> Tuple[float, float]:
    """Return the (lower, upper) IQR outlier bounds of a numeric column."""
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值，无法计算IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def _outlier_mask(df, column) -> pd.Series:
    series = _numeric_series(df, column)
    lower, upper = iqr_bounds(df, column)
    return ((series < lower) | (series > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """Return the rows of df whose value in `column` is an IQR outlier."""
    mask = _outlier_mask(df, column)
    return df.loc[mask].copy()


def mark_outliers(df, column) -> pd.DataFrame:
    """Add a boolean marker column '<column>_异常标记' for IQR outliers."""
    mask = _outlier_mask(df, column)
    result = df.copy()
    result[f"{column}_异常标记"] = mask.values
    return result


def replace_outliers(df, column, strategy="median") -> pd.DataFrame:
    """Handle IQR outliers.

    strategy:
      'median'   - replace outliers with the median of non-outlier values
      'boundary' - clip outliers to the IQR bounds
      'null'     - set outliers to missing values
    """
    if strategy not in OUTLIER_STRATEGIES:
        raise ValueError(f"不支持的异常值处理方式: {strategy}")
    series = _numeric_series(df, column)
    mask = _outlier_mask(df, column)
    lower, upper = iqr_bounds(df, column)
    result = df.copy()
    if strategy == "median":
        normal = series[~mask].dropna()
        if normal.empty:
            raise ValueError("没有非异常值可用于计算中位数。")
        result.loc[mask, column] = float(normal.median())
    elif strategy == "boundary":
        result[column] = series.clip(lower, upper)
    else:
        result.loc[mask, column] = np.nan
    return result


# ---------------------------------------------------------------------------
# Normalization
# ---------------------------------------------------------------------------

def zscore_normalize(df, column, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a Z-score normalized column (default name '<column>_zscore')."""
    series = _numeric_series(df, column)
    mean = series.mean()
    std = series.std()
    name = new_column or f"{column}_zscore"
    result = df.copy()
    if pd.isna(std) or std == 0:
        result[name] = np.where(series.isna(), np.nan, 0.0)
    else:
        result[name] = (series - mean) / std
    return result


# ---------------------------------------------------------------------------
# Descriptive statistics
# ---------------------------------------------------------------------------

def get_descriptive_stats(df, column) -> dict:
    """Descriptive statistics.

    Numerical column: keys 'mean', 'median', 'std', 'range', 'quartiles'
    (quartiles is a dict with keys '25%' and '75%').
    Categorical column: keys 'counts', 'frequencies' (dict value -> number),
    'mode' and 'unique_count'.
    """
    check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        values = series.dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        std = float(values.std()) if len(values) > 1 else float("nan")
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
    values = series.dropna()
    counts = values.value_counts(sort=True)
    total = int(counts.sum())
    counts_dict = {_py(k): int(v) for k, v in counts.items()}
    frequencies = {_py(k): (int(v) / total if total else 0.0) for k, v in counts.items()}
    mode = next(iter(counts_dict)) if counts_dict else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts_dict),
    }


# ---------------------------------------------------------------------------
# Distribution and correlation
# ---------------------------------------------------------------------------

def frequency_distribution(df, column, bins=10, method="width") -> pd.DataFrame:
    """Frequency distribution table of a numeric column.

    method 'width' uses equal-width bins; 'frequency' uses equal-frequency bins.
    Returns columns: 区间, 频数, 频率, 累计频数.
    """
    if method not in BIN_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "width":
        intervals = pd.cut(values, bins=bins, include_lowest=True)
    else:
        intervals = pd.qcut(values, q=bins, duplicates="drop")
    counts = intervals.value_counts(sort=False)
    total = int(counts.sum())
    freq = [round(int(c) / total, 4) if total else 0.0 for c in counts.values]
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": [int(c) for c in counts.values],
        "频率": freq,
        "累计频数": [int(c) for c in np.cumsum(counts.values)],
    })


def correlation_matrix(df, columns: Sequence[str], method="pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numeric columns."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段计算相关系数。")
    for col in columns:
        _numeric_series(df, col)
    return df[columns].corr(method=method).round(4)
