"""Statistical analysis and outlier detection.

Interface:
    detect_outliers_iqr(df, column) -> DataFrame
    get_descriptive_stats(df, column) -> dict
"""
import numpy as np
import pandas as pd

NUMERIC_DISTINCT_THRESHOLD = 10


def to_numeric_series(series):
    """Return the series as a float Series if its values are numeric.

    Accepts numeric dtypes and object/text columns whose non-missing values
    all look like numbers (e.g. "12.5" or "1,000"). Returns None for boolean,
    datetime, empty or non-numeric data.
    """
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return None
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)

    non_null = series.dropna()
    if non_null.empty:
        return None

    def convert(v):
        if isinstance(v, (bool, np.bool_)):
            return None
        if isinstance(v, (int, float, np.integer, np.floating)):
            return float(v)
        if isinstance(v, str):
            try:
                return float(v.strip().replace(",", ""))
            except ValueError:
                return None
        return None

    converted = [convert(v) for v in non_null.values]
    if any(c is None for c in converted):
        return None

    values = np.full(len(series), np.nan, dtype=float)
    values[series.notna().values] = np.asarray(converted, dtype=float)
    return pd.Series(values, index=series.index)


def field_kind(series):
    """Classify a field as 'date', 'categorical', 'numerical' or 'text'.

    - datetime dtype -> 'date'
    - boolean dtype -> 'categorical'
    - numeric (including numeric text) with more than 10 distinct values -> 'numerical'
    - numeric with 10 or fewer distinct values -> 'categorical'
    - any other data -> 'text' (text fields are not treated as categorical)
    """
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    numeric = to_numeric_series(series)
    if numeric is None:
        return "text"
    if numeric.nunique(dropna=True) > NUMERIC_DISTINCT_THRESHOLD:
        return "numerical"
    return "categorical"


def require_numeric(df, column):
    """Raise an error if the column is missing or not numeric."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if to_numeric_series(df[column]) is None:
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def iqr_bounds(series):
    """Return the (lower, upper) IQR outlier boundaries of a numeric series."""
    s = to_numeric_series(series)
    if s is None:
        return float("nan"), float("nan")
    s = s.dropna()
    if s.empty:
        return float("nan"), float("nan")
    q1 = s.quantile(0.25)
    q3 = s.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in `column` is an IQR outlier."""
    require_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    series = to_numeric_series(df[column])
    mask = (series < lower) | (series > upper)
    return df[mask.fillna(False).values].copy()


def get_descriptive_stats(df, column):
    """Compute descriptive statistics for one column.

    Numeric column (numeric dtype) -> keys: mean, median, std, range, quartiles
        (quartiles is a dict with keys "25%" and "75%").
    Other column (text / categorical / date / boolean) -> keys: counts,
        frequencies, mode, unique_count.
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]

    is_numeric = (pd.api.types.is_numeric_dtype(series)
                  and not pd.api.types.is_bool_dtype(series))
    if is_numeric:
        s = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if s.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": float(s.std()) if len(s) > 1 else 0.0,
            "range": float(s.max() - s.min()),
            "quartiles": {
                "25%": float(s.quantile(0.25)),
                "75%": float(s.quantile(0.75)),
            },
        }

    valid = series.dropna()
    counts = valid.value_counts()
    total = int(counts.sum())
    frequencies = {k: (float(v) / total if total else 0.0) for k, v in counts.items()}
    mode = counts.index[0] if len(counts) else None
    return {
        "counts": {k: int(v) for k, v in counts.items()},
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts.shape[0]),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Build a frequency distribution table for a numerical column.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    require_numeric(df, column)
    if bins < 2:
        raise ValueError("分箱数必须不小于 2。")
    s = to_numeric_series(df[column]).dropna()
    if s.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "width":
        categories = pd.cut(s, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 'width' 或 'frequency'。")

    counts = categories.value_counts(sort=False)
    total = int(len(s))
    values = counts.values.astype(int)
    return pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": values,
        "频率": values / total,
        "累计频率": np.cumsum(values) / total,
    })


def correlation_matrix(df, method="pearson"):
    """Correlation matrix of all numeric columns (method: pearson / spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 'pearson' 或 'spearman'。")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return numeric.corr(method=method)
