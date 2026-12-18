"""Statistical analysis: descriptive statistics, outliers, distributions and correlations."""

from __future__ import annotations

import warnings
from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

TYPE_LABELS: Dict[str, str] = {
    "numerical": "数值型",
    "categorical": "分类型",
    "date": "日期型",
}


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def infer_column_type(series: pd.Series) -> str:
    """Return 'numerical', 'categorical' or 'date' for a column."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"

    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    sample = non_null.astype(str).head(100)
    if pd.to_numeric(sample, errors="coerce").notna().all():
        return "numerical"

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(sample, errors="coerce")
        except (ValueError, TypeError, OverflowError):
            return "categorical"
    if parsed.notna().all():
        return "date"
    return "categorical"


def iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float]:
    """Return (Q1, Q3, lower_bound, upper_bound) using the 1.5 * IQR rule."""
    numeric = _to_numeric(series).dropna()
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def iqr_outlier_mask(series: pd.Series) -> pd.Series:
    """Boolean mask marking IQR outliers."""
    numeric = _to_numeric(series)
    _, _, lower, upper = iqr_bounds(numeric)
    mask = (numeric < lower) | (numeric > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of ``df`` whose value in ``column`` is an IQR outlier."""
    _require_column(df, column)
    if _to_numeric(df[column]).notna().sum() == 0:
        raise ValueError(f"字段 {column} 中没有可用的数值，无法进行 IQR 异常值检测")
    mask = iqr_outlier_mask(df[column])
    return df[mask].copy()


def zscore_values(series: pd.Series) -> pd.Series:
    """Compute Z-scores ((x - mean) / std). Returns NaN if std is zero or undefined."""
    numeric = _to_numeric(series)
    std = numeric.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.nan, index=numeric.index)
    return (numeric - numeric.mean()) / std


def zscore_outlier_mask(series: pd.Series, threshold: float) -> pd.Series:
    """Boolean mask where |z| > threshold."""
    z = zscore_values(series)
    return (z.abs() > threshold).fillna(False).astype(bool)


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics for one column.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column keys: counts, frequencies, mode, unique_count.
    """
    _require_column(df, column)
    series = df[column]
    kind = infer_column_type(series)

    if kind == "numerical":
        numeric = _to_numeric(series).dropna().astype(float)
        if numeric.empty:
            raise ValueError(f"字段 {column} 中没有有效数值")
        std = float(numeric.std(ddof=1)) if len(numeric) > 1 else 0.0
        return {
            "mean": float(numeric.mean()),
            "median": float(numeric.median()),
            "std": std,
            "range": float(numeric.max() - numeric.min()),
            "quartiles": {
                "25%": float(numeric.quantile(0.25)),
                "75%": float(numeric.quantile(0.75)),
            },
        }

    non_null = series.dropna()
    total = int(non_null.shape[0])
    value_counts = non_null.value_counts(dropna=True)
    counts = {key: int(val) for key, val in value_counts.items()}
    frequencies = {key: (val / total if total else 0.0) for key, val in counts.items()}
    mode = value_counts.index[0] if not value_counts.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts)),
    }


def frequency_distribution(
    df: pd.DataFrame, column: str, bins: int = 10, method: str = "width"
) -> pd.DataFrame:
    """Frequency distribution table for a numerical column.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    _require_column(df, column)
    if bins < 1:
        raise ValueError("分箱数必须为正整数")
    numeric = _to_numeric(df[column]).dropna()
    if numeric.empty:
        raise ValueError(f"字段 {column} 中没有有效数值，无法生成频数分布")

    if method == "width":
        categories = pd.cut(numeric, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）")

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame(
        {
            "区间": [str(interval) for interval in counts.index],
            "频数": counts.values.astype(int),
            "频率": counts.values / total if total else 0.0,
            "累计频数": cumulative.values.astype(int),
        }
    )


def correlation_matrix(
    df: pd.DataFrame, columns: Optional[Sequence[str]] = None, method: str = "pearson"
) -> pd.DataFrame:
    """Correlation coefficient matrix among numerical columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")
    if columns is None:
        cols = [c for c in df.columns if infer_column_type(df[c]) == "numerical"]
    else:
        cols = list(columns)
        for c in cols:
            _require_column(df, c)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数")
    numeric = pd.DataFrame({c: _to_numeric(df[c]) for c in cols})
    return numeric.corr(method=method)
