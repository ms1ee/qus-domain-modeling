"""Outlier detection, descriptive statistics, distribution and correlation analysis."""

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from data_io import TYPE_LABELS, infer_column_type

NUMERIC_CATEGORY_THRESHOLD = 10


def numeric_columns(df):
    """Return the names of numeric (non-boolean) columns."""
    return [
        column
        for column in df.columns
        if ptypes.is_numeric_dtype(df[column]) and not ptypes.is_bool_dtype(df[column])
    ]


def _ensure_numeric(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not ptypes.is_numeric_dtype(df[column]) or ptypes.is_bool_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值字段。")


def is_numerical_column(series):
    """A field is numerical when it is numeric with more than 10 distinct values."""
    return (
        ptypes.is_numeric_dtype(series)
        and not ptypes.is_bool_dtype(series)
        and series.dropna().nunique() > NUMERIC_CATEGORY_THRESHOLD
    )


def get_outlier_mask_iqr(df, column):
    """Boolean mask of values outside [Q1 - 1.5*IQR, Q3 + 1.5*IQR]."""
    _ensure_numeric(df, column)
    series = df[column]
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    mask = get_outlier_mask_iqr(df, column)
    return df[mask].copy()


def zscore_series(series):
    """Z-score normalisation (sample standard deviation). Returns NaN series if undefined."""
    values = pd.to_numeric(series, errors="coerce")
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(np.nan, index=series.index, dtype=float)
    return (values - mean) / std


def _categorical_stats(non_null):
    counts = non_null.value_counts(sort=True)
    total = int(counts.sum())
    mode_value = counts.index[0]
    if hasattr(mode_value, "item"):
        mode_value = mode_value.item()
    return {
        "counts": {key: int(value) for key, value in counts.items()},
        "frequencies": {key: float(value) / total for key, value in counts.items()},
        "mode": mode_value,
        "unique_count": int(counts.shape[0]),
    }


def _numerical_stats(non_null):
    values = non_null.astype(float)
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


def get_descriptive_stats(df, column):
    """Descriptive statistics for a field.

    Numeric fields always provide numerical keys: mean, median, std, range, quartiles.
    Numeric fields with 10 or fewer distinct values additionally provide the categorical
    keys: counts, frequencies, mode, unique_count.
    Non-numeric fields (text, date, boolean) provide categorical keys: counts,
    frequencies, mode, unique_count, plus field_type.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    non_null = series.dropna()
    if non_null.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")

    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        result = _numerical_stats(non_null)
        if non_null.nunique() <= NUMERIC_CATEGORY_THRESHOLD:
            result.update(_categorical_stats(non_null))
        return result

    result = _categorical_stats(non_null)
    result["field_type"] = TYPE_LABELS.get(infer_column_type(series), "文本")
    return result


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency table for a numerical field using equal-width or equal-frequency bins."""
    _ensure_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame(
        {
            "区间": [str(interval) for interval in counts.index],
            "频数": counts.values.astype(int),
        }
    )
    result["频率"] = result["频数"] / total if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, columns=None, method="pearson"):
    """Correlation matrix among numerical fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if columns is None:
        columns = numeric_columns(df)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    for column in columns:
        _ensure_numeric(df, column)
    return df[columns].corr(method=method)
