"""Statistical analysis: descriptive statistics, outliers, distributions and correlations."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

from data_io import NUMERIC_TYPE, infer_column_type

CORRELATION_METHODS = ("pearson", "spearman")
Z_SCORE_DEFAULT_THRESHOLD = 3.0


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _native(value: Any) -> Any:
    return value.item() if isinstance(value, np.generic) else value


def to_numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _ensure_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def _require_numeric_column(df: pd.DataFrame, column: str) -> None:
    _ensure_column(df, column)
    if infer_column_type(df[column]) != NUMERIC_TYPE:
        raise ValueError(f"字段 “{column}” 不是数值型字段。")


# ----------------------------------------------------------------- IQR outliers

def iqr_bounds(values: pd.Series) -> Tuple[float, float, float, float]:
    """Return (Q1, Q3, lower fence, upper fence) using the 1.5*IQR rule."""
    clean = values.dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def outlier_mask_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    numeric = to_numeric_series(df, column)
    _, _, lower, upper = iqr_bounds(numeric)
    return ((numeric < lower) | (numeric > upper)).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in `column` is an IQR outlier."""
    _require_numeric_column(df, column)
    return df[outlier_mask_iqr(df, column)]


# -------------------------------------------------------------- Z-score method

def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score normalisation of a numerical column: (x - mean) / std (sample std)."""
    numeric = to_numeric_series(df, column)
    clean = numeric.dropna()
    if len(clean) < 2:
        raise ValueError("Z 分数计算至少需要两个有效数值。")
    mean = float(clean.mean())
    std = float(clean.std())
    if std == 0 or pd.isna(std):
        return pd.Series(np.where(numeric.notna(), 0.0, np.nan), index=df.index)
    return (numeric - mean) / std


def outlier_mask_zscore(df: pd.DataFrame, column: str,
                        threshold: float = Z_SCORE_DEFAULT_THRESHOLD) -> pd.Series:
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_series(df, column)
    return (z.abs() > threshold).astype(bool)


def detect_outliers_zscore(df: pd.DataFrame, column: str,
                           threshold: float = Z_SCORE_DEFAULT_THRESHOLD) -> pd.DataFrame:
    _require_numeric_column(df, column)
    return df[outlier_mask_zscore(df, column, threshold)]


# -------------------------------------------------------- descriptive statistics

def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std, range, quartiles({"25%", "75%"}).
    Categorical column -> keys: counts, frequencies, mode, unique_count.
    """
    _ensure_column(df, column)
    series = df[column]
    if infer_column_type(series) == NUMERIC_TYPE:
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
        q25 = float(values.quantile(0.25))
        q75 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q25, "75%": q75},
        }

    clean = series.dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数据。")
    counts_series = clean.value_counts(sort=True)
    total = int(counts_series.sum())
    counts = {_native(k): int(v) for k, v in counts_series.items()}
    frequencies = {_native(k): float(v) / total for k, v in counts_series.items()}
    mode = _native(counts_series.index[0])
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts_series.size),
    }


# ------------------------------------------------------- distribution analysis

def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """Frequency table of a numerical field using equal-width or equal-frequency bins."""
    _require_numeric_column(df, column)
    if bins < 2:
        raise ValueError("分箱数量至少为 2。")
    values = to_numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": np.round(counts.values / total, 4),
        "累计频数": cumulative.values.astype(int),
        "累计频率": np.round(cumulative.values / total, 4),
    })


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str],
                       method: str = "pearson") -> pd.DataFrame:
    """Pairwise correlation coefficients between numerical fields."""
    method = method.lower()
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    cols: List[str] = list(columns)
    if len(cols) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    for column in cols:
        _require_numeric_column(df, column)
    frame = pd.DataFrame({c: to_numeric_series(df, c) for c in cols})
    return frame.corr(method=method).round(4)
