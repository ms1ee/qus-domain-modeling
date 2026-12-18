"""Statistical analysis utilities: descriptive statistics, outliers, distributions and correlations."""

import math
import warnings

import numpy as np
import pandas as pd

CATEGORICAL_MAX_UNIQUE = 10
DATE_SAMPLE_SIZE = 200
DATE_MATCH_RATIO = 0.9
NUMERIC_TEXT_RATIO = 0.5
OUTLIER_METHODS = ("iqr", "zscore")
CORRELATION_METHODS = ("pearson", "spearman")


def to_python(value):
    """Convert numpy scalar types to native Python types."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def is_numeric_series(series):
    """Return True for numeric (non-boolean) series."""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def require_numeric(df, column):
    """Return the column as a Series, raising ValueError (Chinese message) if it is not numeric."""
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    series = df[column]
    if not is_numeric_series(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return series


def first_mode(series):
    """Mode of a series; ties are broken by the value that appears first. NaN if no valid values."""
    values = series.dropna()
    if values.empty:
        return float("nan")
    counts = values.value_counts()
    top = counts[counts == counts.max()].index
    return values[values.isin(top)].iloc[0]


def _looks_like_date(series):
    """Heuristically decide whether an object-typed series holds date strings."""
    values = series.dropna().astype(str).head(DATE_SAMPLE_SIZE)
    if values.empty:
        return False
    if pd.to_numeric(values, errors="coerce").notna().mean() >= NUMERIC_TEXT_RATIO:
        return False
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(values, errors="coerce")
    return bool(parsed.notna().mean() >= DATE_MATCH_RATIO)


def classify_column(series):
    """
    Classify a field.
    Returns 'numerical' (numeric with more than 10 distinct values),
    'categorical' (numeric with 10 or fewer distinct values, or boolean),
    'date', or 'text' (non-numeric, non-date; text fields are never categorical).
    """
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        nunique = int(series.dropna().nunique())
        return "numerical" if nunique > CATEGORICAL_MAX_UNIQUE else "categorical"
    if _looks_like_date(series):
        return "date"
    return "text"


def iqr_bounds(series):
    """Return (lower, upper) IQR outlier fences: Q1 - 1.5*IQR and Q3 + 1.5*IQR."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        return float("nan"), float("nan")
    q1 = clean.quantile(0.25)
    q3 = clean.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def zscore_bounds(series, threshold):
    """Return (lower, upper) bounds mean +/- threshold * std (sample std)."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if len(clean) < 2:
        return float("-inf"), float("inf")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    if not math.isfinite(std) or std == 0:
        return float("-inf"), float("inf")
    return mean - threshold * std, mean + threshold * std


def outlier_bounds(series, method="iqr", threshold=3.0):
    """Return (lower, upper) outlier bounds for the chosen method."""
    if method == "iqr":
        return iqr_bounds(series)
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        return zscore_bounds(series, threshold)
    raise ValueError("不支持的异常值检测方法，可选：iqr 或 zscore。")


def outlier_mask(df, column, method="iqr", threshold=3.0):
    """Return a boolean Series marking outlier rows of a numeric column."""
    series = require_numeric(df, column)
    lower, upper = outlier_bounds(series, method, threshold)
    mask = (series < lower) | (series > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR fences."""
    return df.loc[outlier_mask(df, column, "iqr")].copy()


def detect_outliers_zscore(df, column, threshold):
    """Return the rows of df whose absolute Z-score exceeds threshold."""
    return df.loc[outlier_mask(df, column, "zscore", threshold)].copy()


def zscore_series(series):
    """Return the Z-score transformed values of a numeric series."""
    values = pd.to_numeric(series, errors="coerce")
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=values.index)
    return (values - mean) / std


def zscore_normalize(df, column):
    """Return a copy of df with an added column '<column>_zscore' holding Z-scores."""
    series = require_numeric(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(series)
    return result


def _numerical_keys(series):
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("字段没有有效数值，无法计算描述性统计。")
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


def _categorical_keys(series):
    value_counts = series.dropna().value_counts()
    total = int(value_counts.sum())
    counts = {to_python(k): int(v) for k, v in value_counts.items()}
    frequencies = {to_python(k): (float(v) / total if total else 0.0)
                   for k, v in value_counts.items()}
    mode = to_python(value_counts.index[0]) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def get_descriptive_stats(df, column):
    """
    Descriptive statistics for one field.
    Numeric fields: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical fields: counts, frequencies (rate per value), mode, unique_count.
    Text/date fields: type-specific summary (text fields also get counts, frequencies, mode, unique_count).
    """
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    series = df[column]
    kind = classify_column(series)

    if kind == "numerical":
        return _numerical_keys(series)

    if kind == "categorical":
        result = {}
        if is_numeric_series(series):
            result.update(_numerical_keys(series))
        result.update(_categorical_keys(series))
        return result

    if kind == "date":
        dates = pd.to_datetime(series, errors="coerce").dropna()
        return {
            "type": "date",
            "min": str(dates.min()) if not dates.empty else None,
            "max": str(dates.max()) if not dates.empty else None,
            "unique_count": int(series.nunique(dropna=True)),
        }

    result = {"type": "text"}
    result.update(_categorical_keys(series.astype(object).where(series.notna(), None)))
    return result


def frequency_distribution(df, column, bins=10, method="width"):
    """
    Frequency distribution table for a numeric field.
    method: 'width' (equal-width bins via pd.cut) or 'frequency' (equal-frequency bins via pd.qcut).
    """
    series = require_numeric(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if bins < 2:
        raise ValueError("分箱数必须不小于 2。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("不支持的分箱方式，可选：width 或 frequency。")
    counts = categories.value_counts(sort=False)
    result = pd.DataFrame({
        "interval": counts.index.astype(str),
        "count": counts.values.astype(int),
    })
    total = result["count"].sum()
    result["frequency"] = result["count"] / total if total else 0.0
    result["cumulative_count"] = result["count"].cumsum()
    return result


def correlation_matrix(df, method="pearson", columns=None):
    """Correlation matrix of numeric fields using 'pearson' or 'spearman'."""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法，可选：pearson 或 spearman。")
    if columns is None:
        columns = [c for c in df.columns
                   if is_numeric_series(df[c]) and df[c].nunique(dropna=True) > 1]
    if len(columns) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[columns].corr(method=method)
