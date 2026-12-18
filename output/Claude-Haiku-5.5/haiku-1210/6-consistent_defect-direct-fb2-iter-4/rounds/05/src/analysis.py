"""Statistical analysis helpers.

Provides field type detection, descriptive statistics, IQR and Z-score outlier
detection, frequency distribution tables and correlation coefficients.
"""

from __future__ import annotations

import warnings
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd

CATEGORICAL_MAX_DISTINCT = 10
DATE_PARSE_THRESHOLD = 0.9
NUMERIC_PARSE_THRESHOLD = 0.9
IQR_MULTIPLIER = 1.5
CORRELATION_METHODS = ("pearson", "spearman")
BIN_METHODS = ("equal_width", "equal_frequency")
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none"}


def check_column(df: pd.DataFrame, column: Any) -> None:
    """Validate that df is a DataFrame and that column exists in it."""
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")


def to_python(value: Any) -> Any:
    """Convert numpy scalar types to native Python types."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def clean_missing(series: pd.Series) -> pd.Series:
    """Replace blank strings and NA-like tokens with NaN (object columns only)."""
    if (
        pd.api.types.is_numeric_dtype(series)
        or pd.api.types.is_datetime64_any_dtype(series)
        or pd.api.types.is_bool_dtype(series)
    ):
        return series

    def _fix(value: Any) -> Any:
        if isinstance(value, str) and value.strip().lower() in MISSING_TOKENS:
            return np.nan
        return value

    return series.map(_fix)


def as_numeric(series: pd.Series) -> pd.Series:
    """Convert a series to float, coercing invalid entries to NaN."""
    return pd.to_numeric(clean_missing(series), errors="coerce").astype(float)


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse a series into datetimes; unparseable entries become NaT."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series.copy()
    mask = series.notna()
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    if mask.any():
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(series[mask].astype(str).str.strip(), errors="coerce")
        result.loc[mask] = parsed
    return result


def ordered_value_counts(series: pd.Series) -> pd.Series:
    """Counts of non-null values sorted by frequency (descending).

    Ties are kept in order of first appearance, so the first element is the
    most frequent value that appears earliest in the data.
    """
    non_null = series.dropna()
    freq = non_null.value_counts(sort=False)
    appearance = list(non_null.drop_duplicates())
    ordered = sorted(appearance, key=lambda value: -int(freq[value]))
    return pd.Series([int(freq[value]) for value in ordered], index=ordered, dtype="int64")


def detect_field_type(series: pd.Series) -> str:
    """Return the base field type: 'numerical', 'date' or 'text'."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "text"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    cleaned = clean_missing(series)
    non_null = cleaned.dropna()
    if non_null.empty:
        return "text"
    numeric_ratio = pd.to_numeric(non_null, errors="coerce").notna().mean()
    if numeric_ratio >= NUMERIC_PARSE_THRESHOLD:
        return "numerical"
    if parse_dates(non_null).notna().mean() >= DATE_PARSE_THRESHOLD:
        return "date"
    return "text"


def get_field_kind(series: pd.Series) -> str:
    """Return 'numerical', 'categorical', 'date' or 'text'.

    Numerical fields with at most CATEGORICAL_MAX_DISTINCT distinct values are
    categorical. Text fields are never categorical in field metadata.
    """
    kind = detect_field_type(series)
    if kind == "numerical" and clean_missing(series).nunique(dropna=True) <= CATEGORICAL_MAX_DISTINCT:
        return "categorical"
    return kind


def numeric_fields(df: pd.DataFrame, include_categorical: bool = True) -> List[Any]:
    """List numeric field names (optionally including categorical-coded numbers)."""
    fields = []
    for column in df.columns:
        kind = get_field_kind(df[column])
        if kind == "numerical" or (include_categorical and kind == "categorical"):
            fields.append(column)
    return fields


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Compute descriptive statistics for a column.

    numerical column -> keys: mean, median, std, range, quartiles ({"25%", "75%"})
    categorical column -> keys: counts, frequencies, mode, unique_count
    text column -> keys: unique_count, mode
    date column -> keys: min, max, range_days
    """
    check_column(df, column)
    raw = df[column]
    cleaned = clean_missing(raw)
    kind = get_field_kind(cleaned)
    # Native numeric dtypes (int/float) are numerical fields for descriptive statistics.
    if kind == "categorical" and pd.api.types.is_numeric_dtype(raw) and not pd.api.types.is_bool_dtype(raw):
        kind = "numerical"
    if kind == "text" and cleaned.nunique(dropna=True) <= CATEGORICAL_MAX_DISTINCT:
        kind = "categorical"

    if kind == "numerical":
        values = as_numeric(cleaned).dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效的数值。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    if kind == "categorical":
        counts_series = ordered_value_counts(cleaned)
        if counts_series.empty:
            raise ValueError(f"字段 {column} 没有有效的取值。")
        total = int(counts_series.sum())
        counts = {to_python(key): int(value) for key, value in counts_series.items()}
        frequencies = {to_python(key): int(value) / total for key, value in counts_series.items()}
        mode = next(iter(counts))
        return {
            "counts": counts,
            "frequencies": frequencies,
            "mode": mode,
            "unique_count": len(counts),
        }

    if kind == "text":
        counts_series = ordered_value_counts(cleaned.dropna().astype(str))
        mode = to_python(counts_series.index[0]) if counts_series.size else None
        return {"unique_count": int(counts_series.size), "mode": mode}

    dates = parse_dates(cleaned).dropna()
    if dates.empty:
        raise ValueError(f"字段 {column} 没有有效的日期。")
    earliest = dates.min()
    latest = dates.max()
    return {
        "min": earliest.strftime("%Y-%m-%d"),
        "max": latest.strftime("%Y-%m-%d"),
        "range_days": int((latest - earliest).days),
    }


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """Return the (lower, upper) IQR outlier bounds of a numeric series."""
    values = as_numeric(series).dropna()
    if values.empty:
        raise ValueError("字段没有有效的数值，无法计算 IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def iqr_outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """Boolean mask of IQR outliers for a numeric column."""
    check_column(df, column)
    lower, upper = iqr_bounds(df[column])
    values = as_numeric(df[column])
    return ((values < lower) | (values > upper)).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask].copy()


def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score normalisation of a numeric column (population standard deviation)."""
    check_column(df, column)
    values = as_numeric(df[column])
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(mean) or pd.isna(std):
        raise ValueError("字段没有有效的数值，无法计算 Z-score。")
    if std == 0:
        return values * 0.0
    return (values - mean) / std


def zscore_outlier_mask(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    """Boolean mask where |z-score| exceeds the user-specified threshold."""
    if not isinstance(threshold, (int, float)) or threshold <= 0:
        raise ValueError("Z-score 阈值必须为大于 0 的数值。")
    z_values = zscore_series(df, column)
    return (z_values.abs() > threshold).astype(bool)


def frequency_distribution(
    df: pd.DataFrame, column: str, bins: int = 10, method: str = "equal_width"
) -> pd.DataFrame:
    """Frequency distribution table for a numerical field.

    method: 'equal_width' (pd.cut) or 'equal_frequency' (pd.qcut).
    """
    check_column(df, column)
    if detect_field_type(df[column]) != "numerical":
        raise ValueError("频数分布仅适用于数值字段。")
    if method not in BIN_METHODS:
        raise ValueError("分箱方式无效，应为 equal_width 或 equal_frequency。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = as_numeric(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效的数值。")

    if method == "equal_width":
        binned = pd.cut(values, bins=bins, include_lowest=True)
    else:
        binned = pd.qcut(values, q=bins, duplicates="drop")

    counts = binned.value_counts(sort=False)
    counts_arr = counts.to_numpy(dtype=int)
    total = int(counts_arr.sum())
    frequency = counts_arr / total if total else np.zeros(len(counts_arr))
    return pd.DataFrame(
        {
            "区间": [str(interval) for interval in counts.index],
            "频数": counts_arr,
            "频率": np.round(frequency, 4),
            "累计频数": np.cumsum(counts_arr),
        }
    )


def correlation_matrix(df: pd.DataFrame, columns: Sequence[Any], method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关系数计算至少需要两个数值字段。")
    for column in columns:
        check_column(df, column)
        if detect_field_type(df[column]) != "numerical":
            raise ValueError(f"字段 {column} 不是数值字段，无法计算相关系数。")
    data = pd.DataFrame({column: as_numeric(df[column]) for column in columns})
    return data.corr(method=method).round(4)
