"""Statistical analysis: descriptive statistics, outliers, distributions and correlations."""

import numpy as np
import pandas as pd

NUMERIC_RATIO_THRESHOLD = 0.95
CORRELATION_METHODS = ("pearson", "spearman")


def check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def to_numeric_series(series):
    """Convert a Series to float, coercing non-numeric entries to NaN."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    cleaned = series.map(lambda v: v.strip() if isinstance(v, str) else v)
    return pd.to_numeric(cleaned, errors="coerce")


def is_numerical_column(series):
    """True if the column is numeric or (almost) entirely parseable as numbers."""
    if pd.api.types.is_bool_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    if pd.api.types.is_datetime64_any_dtype(series):
        return False
    values = series.dropna()
    if values.empty:
        return False
    ratio = to_numeric_series(values).notna().mean()
    return bool(ratio >= NUMERIC_RATIO_THRESHOLD)


def iqr_bounds(df, column, k=1.5):
    """Return (lower, upper) IQR fence values for a numerical column."""
    check_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


def zscore_series(df, column):
    """Z-score standardisation using sample standard deviation."""
    check_column(df, column)
    values = to_numeric_series(df[column])
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=values.index)
    return (values - mean) / std


def zscore_bounds(df, column, threshold=3.0):
    check_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    mean = float(values.mean())
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return mean - threshold * std, mean + threshold * std


def outlier_bounds(df, column, method="iqr", k=1.5, threshold=3.0):
    if method == "iqr":
        return iqr_bounds(df, column, k)
    if method == "zscore":
        return zscore_bounds(df, column, threshold)
    raise ValueError("未知的异常检测方法。")


def outlier_mask(df, column, method="iqr", k=1.5, threshold=3.0):
    """Boolean Series marking outlier rows."""
    lower, upper = outlier_bounds(df, column, method, k, threshold)
    values = to_numeric_series(df[column])
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR fences."""
    mask = outlier_mask(df, column, method="iqr")
    return df[mask].copy()


def detect_outliers_zscore(df, column, threshold=3.0):
    mask = outlier_mask(df, column, method="zscore", threshold=threshold)
    return df[mask].copy()


def zscore_normalize(df, column):
    """Return a copy of df with an added column '<column>_zscore'."""
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(df, column).values
    return result


def _nan_numeric_stats():
    return {
        "mean": float("nan"),
        "median": float("nan"),
        "std": float("nan"),
        "range": float("nan"),
        "quartiles": {"25%": float("nan"), "75%": float("nan")},
    }


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column -> keys: mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical column -> keys: counts, frequencies (ratios), mode (single most frequent
    value; ties resolved by first appearance in the data), unique_count.
    """
    check_column(df, column)
    series = df[column]
    if is_numerical_column(series):
        values = to_numeric_series(series).dropna()
        n = len(values)
        if n == 0:
            return _nan_numeric_stats()
        std = float(values.std(ddof=1)) if n > 1 else 0.0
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
    counts = values.value_counts()
    counts_dict = {k: int(v) for k, v in counts.items()}
    total = sum(counts_dict.values())
    frequencies = {k: (v / total if total else 0.0) for k, v in counts_dict.items()}
    mode = None
    if counts_dict:
        top = max(counts_dict.values())
        for candidate in values.unique():
            if counts_dict.get(candidate) == top:
                mode = candidate
                break
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": len(counts_dict),
    }


def frequency_distribution(df, column, bins=10, method="equal_width"):
    """Frequency table for a numerical column using equal-width or equal-frequency bins."""
    check_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError("该字段没有可用的数值数据。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法无效。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    frequency = counts.values.astype(int)
    ratio = frequency / total if total else np.zeros(len(frequency))
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": frequency,
        "频率": ratio,
        "累计频数": np.cumsum(frequency),
    })


def correlation_matrix(df, columns, method="pearson"):
    """Correlation matrix among numerical columns (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    data = {}
    for column in columns:
        check_column(df, column)
        data[str(column)] = to_numeric_series(df[column]).values
    return pd.DataFrame(data).corr(method=method)
