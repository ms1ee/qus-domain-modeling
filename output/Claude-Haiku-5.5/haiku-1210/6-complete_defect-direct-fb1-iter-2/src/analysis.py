"""Statistical analysis: outliers, descriptive statistics, distributions and correlation."""

from typing import Dict, Tuple

import numpy as np
import pandas as pd


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def _native(value):
    """Convert numpy scalars to native Python types."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def compute_iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float, float, float]:
    """Return (Q1, Q3, lower bound, upper bound) computed with the IQR rule."""
    _require_numeric(df, column)
    s = df[column].dropna().astype(float)
    if s.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows whose value lies outside the IQR bounds of the column."""
    _, _, lower, upper = compute_iqr_bounds(df, column)
    s = df[column]
    mask = s.notna() & ((s < lower) | (s > upper))
    return df[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    Numerical column: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        s = series.dropna().astype(float)
        if s.empty:
            raise ValueError(f"字段 '{column}' 没有有效数据。")
        std = float(s.std()) if len(s) > 1 else 0.0
        if np.isnan(std):
            std = 0.0
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": std,
            "range": float(s.max() - s.min()),
            "quartiles": {
                "25%": float(s.quantile(0.25)),
                "75%": float(s.quantile(0.75)),
            },
        }

    s = series.dropna()
    if s.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    total = len(s)
    value_counts = s.value_counts()
    counts: Dict = {}
    frequencies: Dict = {}
    for value, count in value_counts.items():
        key = _native(value)
        counts[key] = int(count)
        frequencies[key] = count / total
    modes = s.mode()
    mode = _native(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(s.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "equal_width") -> pd.DataFrame:
    """Frequency table for a numerical column using equal-width or equal-frequency binning."""
    _require_numeric(df, column)
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    s = df[column].dropna().astype(float)
    if s.empty:
        raise ValueError(f"字段 '{column}' 没有有效数据。")
    if method == "equal_width":
        cats = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 equal_width（等宽）或 equal_frequency（等频）。")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cum = 0
    for interval, count in counts.items():
        cum += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
            "累计频数": cum,
            "累计频率": (cum / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数", "累计频率"])


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix of numerical columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    for col in columns:
        _require_numeric(df, col)
    sub = df[list(columns)].astype(float)
    return sub.corr(method=method)
