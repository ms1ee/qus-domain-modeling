"""Statistical analysis: outlier detection, descriptive statistics,
distribution analysis and correlation."""
from typing import Any, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes


def _check_column(df: pd.DataFrame, column: str) -> None:
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def is_numeric_series(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _require_numeric(series: pd.Series, column: str) -> None:
    if not is_numeric_series(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法执行该分析。")


def iqr_bounds(series: pd.Series, k: float = 1.5) -> Tuple[float, float, float, float]:
    """Return (lower_bound, upper_bound, Q1, Q3) using the IQR rule."""
    clean = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if clean.empty:
        raise ValueError("字段中没有有效的数值数据。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr, q1, q3


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    _check_column(df, column)
    series = df[column]
    _require_numeric(series, column)
    lower, upper, _, _ = iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).astype(bool)
    return df[mask].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score normalization using the sample standard deviation (ddof=1)."""
    s = pd.to_numeric(series, errors="coerce").astype(float)
    mean = s.mean()
    std = s.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(s.isna(), np.nan, 0.0), index=s.index)
    return (s - mean) / std


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """Return rows whose absolute z-score exceeds threshold."""
    _check_column(df, column)
    _require_numeric(df[column], column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_series(df[column])
    mask = (z.abs() > threshold).astype(bool)
    return df[mask].copy()


def _category_key(value: Any) -> Any:
    """Convert numpy scalars to Python scalars; keep original value otherwise."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies (ratio 0~1), mode, unique_count.
        mode is a single value when there is one most frequent value,
        otherwise a list of all tied most frequent values.
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        clean = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if clean.empty:
            raise ValueError(f"字段 '{column}' 没有有效的数值数据。")
        std = float(clean.std(ddof=1)) if len(clean) > 1 else 0.0
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": std,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    clean = series.dropna()
    if clean.empty:
        return {"counts": {}, "frequencies": {}, "mode": None, "unique_count": 0}
    value_counts = clean.value_counts(sort=True)
    total = int(value_counts.sum())
    counts = {_category_key(k): int(v) for k, v in value_counts.items()}
    frequencies = {_category_key(k): float(v) / total for k, v in value_counts.items()}
    max_count = value_counts.max()
    modes: List[Any] = [_category_key(k) for k, v in value_counts.items() if v == max_count]
    mode: Any = modes[0] if len(modes) == 1 else modes
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(value_counts.size),
    }


def frequency_distribution(series: pd.Series, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """Frequency distribution table. method: 'width' (equal-width) or 'frequency' (equal-frequency)."""
    _require_numeric(series, str(series.name))
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    clean = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if clean.empty:
        raise ValueError("字段中没有有效的数值数据。")
    if method == "width":
        categories = pd.cut(clean, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(clean, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 'width' 或 'frequency'。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total if total else 0.0,
        "累计频数": cumulative.values.astype(int),
        "累计频率": cumulative.values / total if total else 0.0,
    })


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[str]] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix among numeric fields. method: 'pearson' or 'spearman'."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 'pearson' 或 'spearman'。")
    if columns is None:
        cols: List[str] = [c for c in df.columns if is_numeric_series(df[c])]
    else:
        cols = list(columns)
        for c in cols:
            _check_column(df, c)
            _require_numeric(df[c], c)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    numeric = df[cols].apply(pd.to_numeric, errors="coerce")
    return numeric.corr(method=method)
