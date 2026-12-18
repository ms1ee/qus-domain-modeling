"""Outlier detection, Z-score conversion, descriptive statistics,
frequency distribution and correlation analysis."""
import math

import pandas as pd
from pandas.api import types as ptypes

DEFAULT_ZSCORE_THRESHOLD = 3.0
IQR_MULTIPLIER = 1.5
OUTLIER_SUFFIX = "_outlier"
ZSCORE_SUFFIX = "_zscore"
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _numeric_series(df, column):
    _check_column(df, column)
    series = df[column]
    if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段，无法执行该分析。")
    return pd.to_numeric(series, errors="coerce")


def iqr_bounds(df, column):
    """Return (lower, upper) IQR fence values for a numerical field."""
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value lies outside the IQR fences."""
    series = _numeric_series(df, column)
    low, high = iqr_bounds(df, column)
    mask = ((series < low) | (series > high)).fillna(False).astype(bool)
    return df[mask].copy()


def _zscore(series):
    std = series.std(ddof=1)
    if series.count() < 2 or pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index)
    return (series - series.mean()) / std


def zscore_series(df, column):
    """Return Z-score normalized values of a numerical field."""
    return _zscore(_numeric_series(df, column))


def add_zscore_column(df, column):
    """Return a copy of df with an added Z-score normalized column."""
    series = _numeric_series(df, column)
    result = df.copy()
    result[f"{column}{ZSCORE_SUFFIX}"] = _zscore(series)
    return result


def detect_outliers_zscore(df, column, threshold=DEFAULT_ZSCORE_THRESHOLD):
    """Return rows whose |Z-score| exceeds threshold, with the Z-score column appended."""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    series = _numeric_series(df, column)
    z = _zscore(series)
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    result = df[mask].copy()
    result[f"{column}{ZSCORE_SUFFIX}"] = z[mask]
    return result


def handle_outliers(df, column, method="iqr", handling="mark", threshold=DEFAULT_ZSCORE_THRESHOLD):
    """Handle outliers.

    method: 'iqr' or 'zscore'
    handling: 'mark' (adds boolean column '<field>_outlier')
              or 'replace' (clips outliers to the boundary values)
    """
    series = _numeric_series(df, column)
    if method == "iqr":
        low, high = iqr_bounds(df, column)
    elif method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean = series.mean()
        std = series.std(ddof=1)
        low, high = mean - threshold * std, mean + threshold * std
    else:
        raise ValueError("不支持的异常检测方法。")

    flag = ((series < low) | (series > high)).fillna(False).astype(bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}{OUTLIER_SUFFIX}"] = flag
    elif handling == "replace":
        result[column] = series.mask(series < low, low).mask(series > high, high)
    else:
        raise ValueError("不支持的异常值处理方式。")
    return result


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical: keys mean, median, std (sample), range, quartiles {"25%", "75%"}.
    Categorical: keys counts, frequencies (ratios), mode (single most frequent
    value as a string; ties resolved in pandas' sorted order), unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError("该字段没有有效数值。")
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

    values = series.dropna().astype(str)
    if values.empty:
        raise ValueError("该字段没有有效取值。")
    counts = values.value_counts()
    total = int(counts.sum())
    modes = values.mode()
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(modes.iloc[0]),
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, method="width", bins=10):
    """Frequency distribution table with equal-width or equal-frequency binning."""
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值。")
    if method not in BINNING_METHODS:
        raise ValueError("不支持的分箱方式。")
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "interval": [str(i) for i in counts.index],
        "count": [int(c) for c in counts.values],
    })
    table["frequency"] = table["count"] / total if total else 0.0
    table["cumulative_count"] = table["count"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix between numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段计算相关系数。")
    data = pd.DataFrame({c: _numeric_series(df, c) for c in columns})
    return data.corr(method=method)
