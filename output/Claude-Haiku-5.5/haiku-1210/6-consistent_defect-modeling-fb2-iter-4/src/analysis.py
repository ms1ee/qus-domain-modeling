"""Statistical analysis: IQR outliers, descriptive statistics, distributions and correlations.

This module is importable both as ``src.analysis`` and as a top-level ``analysis`` module.
"""

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

CATEGORICAL_MAX_DISTINCT = 10
IQR_MULTIPLIER = 1.5
VALID_BINNING_METHODS = ("equal_width", "equal_frequency")
VALID_CORRELATION_METHODS = ("pearson", "spearman")


def _require_column(df: pd.DataFrame, column: str) -> pd.Series:
    if not isinstance(df, pd.DataFrame):
        raise ValueError("数据格式不正确。")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return df[column]


def _py(value: Any) -> Any:
    """Convert numpy scalars to native Python values."""
    return value.item() if hasattr(value, "item") else value


def coerce_numeric_series(series: pd.Series) -> Optional[pd.Series]:
    """Return a float series if the field is numerical, otherwise None."""
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    if pd.api.types.is_datetime64_any_dtype(series):
        return None
    non_null = int(series.notna().sum())
    if non_null == 0:
        return None
    with np.errstate(all="ignore"):
        converted = pd.to_numeric(series, errors="coerce")
    if int(converted.notna().sum()) < non_null:
        return None
    return converted.astype(float)


def numerical_column_names(df: pd.DataFrame) -> List[str]:
    """Names of all numerical columns (including low-cardinality numeric fields)."""
    return [c for c in df.columns if coerce_numeric_series(df[c]) is not None]


def iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float]:
    """Return (lower_bound, upper_bound, q1, q3) using the IQR method."""
    values = coerce_numeric_series(series)
    if values is None:
        raise ValueError("该字段不是数值字段，无法计算IQR。")
    clean = values.dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr, q1, q3


def iqr_outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """Boolean mask (aligned with df) of IQR outliers in a numerical column."""
    series = _require_column(df, column)
    values = coerce_numeric_series(series)
    if values is None:
        raise ValueError("该字段不是数值字段，无法进行异常值检测。")
    lower, upper, _, _ = iqr_bounds(series)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in `column` is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask.values].copy()


def is_numerical_field(series: pd.Series) -> bool:
    """A field is numerical when it is numeric and has more than 10 distinct values."""
    values = coerce_numeric_series(series)
    if values is None:
        return False
    return int(values.dropna().nunique()) > CATEGORICAL_MAX_DISTINCT


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """
    Descriptive statistics for one column.
    Numerical columns always provide keys "mean", "median", "std", "range", "quartiles"
    ({"25%", "75%"}). Low-cardinality numeric columns (<= 10 distinct values) additionally
    provide the categorical keys.
    Categorical (and text/date) columns provide keys "counts", "frequencies", "mode", "unique_count".
    """
    series = _require_column(df, column)
    result: Dict[str, Any] = {}
    numeric = coerce_numeric_series(series)
    if numeric is not None:
        values = numeric.dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数据。")
        result.update({
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        })
        if int(values.nunique()) > CATEGORICAL_MAX_DISTINCT:
            return result

    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    counts = valid.value_counts()
    total = int(counts.sum())
    result.update({
        "counts": {_py(k): int(c) for k, c in counts.items()},
        "frequencies": {_py(k): (float(c) / total) for k, c in counts.items()},
        "mode": _py(counts.index[0]),
        "unique_count": int(counts.shape[0]),
    })
    return result


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """Frequency distribution of a numerical column using equal-width or equal-frequency bins."""
    series = _require_column(df, column)
    values = coerce_numeric_series(series)
    if values is None:
        raise ValueError("频数分布仅适用于数值字段。")
    if method not in VALID_BINNING_METHODS:
        raise ValueError("不支持的分箱方式。")
    if bin_count < 1:
        raise ValueError("分箱数必须大于0。")
    clean = values.dropna()
    if clean.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(clean, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(clean, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(clean)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
            "rate": (count / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count", "rate"])


def correlation_matrix(df: pd.DataFrame, method: str = "pearson",
                       columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Correlation matrix (Pearson or Spearman) among numerical columns."""
    if method not in VALID_CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    names = list(columns) if columns else numerical_column_names(df)
    data: Dict[str, pd.Series] = {}
    for name in names:
        values = coerce_numeric_series(_require_column(df, name))
        if values is None:
            raise ValueError(f"字段 {name} 不是数值字段，无法计算相关系数。")
        data[name] = values
    if len(data) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    frame = pd.DataFrame(data)
    return frame.corr(method=method)


def correlation_coefficient(df: pd.DataFrame, column_a: str, column_b: str,
                            method: str = "pearson") -> float:
    """Correlation coefficient between two numerical fields."""
    matrix = correlation_matrix(df, method, [column_a, column_b])
    return float(matrix.loc[column_a, column_b])
