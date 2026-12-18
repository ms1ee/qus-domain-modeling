"""Statistical analysis: descriptive statistics, outlier detection, distributions and correlations."""

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

NUMERICAL_DISTINCT_THRESHOLD = 10


def is_plain_numeric(series):
    """True for numeric dtypes that are not boolean."""
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def is_numerical_field(series):
    """Numerical field: numeric with more than 10 distinct non-null values."""
    return is_plain_numeric(series) and series.dropna().nunique() > NUMERICAL_DISTINCT_THRESHOLD


def is_categorical_field(series):
    """Categorical field: numeric with at most 10 distinct non-null values."""
    return is_plain_numeric(series) and series.dropna().nunique() <= NUMERICAL_DISTINCT_THRESHOLD


def numeric_columns(df):
    """Names of all numeric (non-boolean) columns of df."""
    return [column for column in df.columns if is_plain_numeric(df[column])]


def _to_native(value):
    if isinstance(value, np.generic):
        return value.item()
    return value


def _require_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _require_numeric_column(df, column):
    _require_column(df, column)
    if not is_plain_numeric(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")


def get_descriptive_stats(df, column):
    """Descriptive statistics for one field.

    Numerical column returns keys: "mean", "median", "std", "range", "quartiles"
    (dict with keys "25%" and "75%").
    Categorical column returns keys: "counts", "frequencies" (dict value -> number
    each), "mode", "unique_count".
    """
    _require_column(df, column)
    series = df[column]
    if is_numerical_field(series):
        data = series.dropna().astype(float)
        quartiles = data.quantile([0.25, 0.75])
        return {
            "mean": float(data.mean()),
            "median": float(data.median()),
            "std": float(data.std(ddof=1)) if len(data) > 1 else float("nan"),
            "range": float(data.max() - data.min()),
            "quartiles": {
                "25%": float(quartiles.loc[0.25]),
                "75%": float(quartiles.loc[0.75]),
            },
        }

    non_null = series.dropna()
    total = len(non_null)
    value_counts = non_null.value_counts(sort=True)
    counts = {_to_native(key): int(value) for key, value in value_counts.items()}
    frequencies = {key: (value / total if total else 0.0) for key, value in counts.items()}
    mode = _to_native(value_counts.index[0]) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def compute_iqr_bounds(series):
    """Return (Q1, Q3, lower_bound, upper_bound) using the 1.5*IQR rule."""
    data = series.dropna().astype(float)
    if data.empty:
        raise ValueError("该字段没有有效数值数据。")
    q1 = float(data.quantile(0.25))
    q3 = float(data.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    _require_numeric_column(df, column)
    values = df[column].astype(float)
    _, _, lower, upper = compute_iqr_bounds(values)
    mask = values.notna() & ((values < lower) | (values > upper))
    return df[mask].copy()


def zscore_series(series):
    """Z-score normalisation of a numeric series (sample standard deviation)."""
    data = series.astype(float)
    mean = data.mean()
    std = data.std(ddof=1) if data.dropna().shape[0] > 1 else 0.0
    if pd.isna(std) or std == 0:
        return pd.Series(0.0, index=series.index).where(data.notna())
    return (data - mean) / std


def zscore_bounds(series, threshold):
    """Return (lower, upper) bounds mean -/+ threshold * std for a numeric series."""
    data = series.astype(float).dropna()
    mean = float(data.mean()) if len(data) else 0.0
    std = float(data.std(ddof=1)) if len(data) > 1 else 0.0
    if pd.isna(std):
        std = 0.0
    return mean - threshold * std, mean + threshold * std


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency table of a numeric field.

    method "width": equal-width binning (pd.cut); "frequency": equal-frequency
    binning (pd.qcut).
    """
    _require_numeric_column(df, column)
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    if bins < 2:
        raise ValueError("分箱数量必须不少于 2。")
    data = df[column].dropna().astype(float)
    if data.empty:
        raise ValueError("该字段没有有效数值数据。")
    if method == "width":
        categories = pd.cut(data, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(data, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    values = counts.values.astype(int)
    total = int(values.sum())
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": values,
        "频率": values / total if total else np.zeros(len(values)),
        "累计频数": np.cumsum(values),
        "累计频率": np.cumsum(values) / total if total else np.zeros(len(values)),
    })


def correlation_matrix(df, columns=None, method="pearson"):
    """Correlation coefficient matrix between numeric fields (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        selected = numeric_columns(df)
    else:
        selected = list(columns)
        for column in selected:
            _require_numeric_column(df, column)
    if len(selected) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[selected].astype(float).corr(method=method)
