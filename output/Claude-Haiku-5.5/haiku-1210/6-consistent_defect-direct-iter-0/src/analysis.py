"""Statistical analysis: outlier detection, descriptive statistics, distributions and correlations."""

from typing import Any, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

NUMERIC_DISTINCT_THRESHOLD = 10
IQR_MULTIPLIER = 1.5


def coerce_numeric(series: pd.Series) -> Optional[pd.Series]:
    """Return the series as float if it is a numerical field, otherwise None."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    if series.dropna().empty:
        return None
    converted = pd.to_numeric(series, errors="coerce")
    if converted[series.notna()].notna().all():
        return converted.astype(float)
    return None


def is_numeric_field(series: pd.Series) -> bool:
    return coerce_numeric(series) is not None


def is_numerical_field(series: pd.Series) -> bool:
    """Numerical field: numeric values with more than 10 distinct values."""
    numeric = coerce_numeric(series)
    return numeric is not None and numeric.nunique(dropna=True) > NUMERIC_DISTINCT_THRESHOLD


def numeric_column(df: pd.DataFrame, column: Any) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    numeric = coerce_numeric(df[column])
    if numeric is None:
        raise ValueError(f"字段 '{column}' 不是数值字段。")
    return numeric


def iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float, float]:
    """Return (lower_bound, upper_bound, q1, q3, iqr)."""
    values = series.dropna()
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr, q1, q3, iqr


def iqr_outlier_mask(df: pd.DataFrame, column: Any) -> pd.Series:
    series = numeric_column(df, column)
    if series.dropna().empty:
        return pd.Series(False, index=df.index)
    lower, upper, _, _, _ = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: Any) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df[mask]


def zscore_values(df: pd.DataFrame, column: Any) -> pd.Series:
    series = numeric_column(df, column)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (series - mean) / std


def zscore_outlier_mask(df: pd.DataFrame, column: Any, threshold: float) -> pd.Series:
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    z = zscore_values(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_zscore(df: pd.DataFrame, column: Any, threshold: float) -> pd.DataFrame:
    return df[zscore_outlier_mask(df, column, threshold)]


def _py(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return str(value)


def get_descriptive_stats(df: pd.DataFrame, column: Any) -> dict:
    """Descriptive statistics.

    Numerical field (numeric with more than 10 distinct values):
        {"mean", "median", "std", "range", "quartiles": {"25%", "75%"}}
    Categorical field (otherwise):
        {"counts", "frequencies", "mode", "unique_count"}
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    numeric = coerce_numeric(series)
    if numeric is not None and numeric.nunique(dropna=True) > NUMERIC_DISTINCT_THRESHOLD:
        values = numeric.dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }

    non_null = series.dropna()
    counts = non_null.value_counts()
    total = int(counts.sum())
    counts_dict = {_py(key): int(value) for key, value in counts.items()}
    frequencies = {_py(key): (value / total if total else 0.0) for key, value in counts.items()}
    mode = _py(counts.index[0]) if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: Any, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """Frequency distribution table using equal-width ("width") or equal-frequency ("frequency") bins."""
    values = numeric_column(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法分箱。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，应为 width 或 frequency。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": np.round(counts.values / total, 4) if total else np.zeros(len(counts)),
        "累计频数": cumulative.values.astype(int),
    })


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[Any]] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix (pearson or spearman) over numeric fields."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    data = {}
    if columns:
        for column in columns:
            data[column] = numeric_column(df, column)
    else:
        for column in df.columns:
            numeric = coerce_numeric(df[column])
            if numeric is not None:
                data[column] = numeric
    if len(data) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    frame = pd.DataFrame(data)
    return frame.corr(method=method).round(4)
