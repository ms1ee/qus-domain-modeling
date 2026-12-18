"""Statistical analysis utilities: outlier detection, descriptive statistics,
distribution analysis and correlation analysis."""

import numpy as np
import pandas as pd


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("df 必须是 pandas.DataFrame 类型")
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric(series):
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _check_numeric(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段")


def _py(value):
    """Convert numpy scalars to native Python objects."""
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        try:
            return value.item()
        except (ValueError, TypeError):
            return value
    return value


def iqr_bounds(series):
    """Return (lower_bound, upper_bound) computed with the IQR rule."""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        raise ValueError("字段没有有效的数值数据")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    _check_numeric(df, column)
    lower, upper = iqr_bounds(df[column])
    series = df[column]
    mask = (series < lower) | (series > upper)
    return df[mask.fillna(False).astype(bool)].copy()


def zscore_series(series):
    """Return the Z-score transformed series (population standard deviation)."""
    values = pd.to_numeric(series, errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.isna(), np.nan, 0.0), index=values.index)
    return (values - mean) / std


def detect_outliers_zscore(df, column, threshold):
    """Return the rows of df whose absolute Z-score exceeds threshold."""
    _check_numeric(df, column)
    try:
        threshold = float(threshold)
    except (TypeError, ValueError):
        raise ValueError("Z-score 阈值必须是数字")
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0")
    z = zscore_series(df[column]).abs()
    mask = z > threshold
    return df[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics for a numerical or categorical column.

    Numerical: keys "mean", "median", "std", "range", "quartiles" ({"25%", "75%"}).
    Categorical: keys "counts", "frequencies", "mode", "unique_count".
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        std = float(values.std()) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }

    valid = series.dropna()
    if valid.empty:
        raise ValueError(f"字段 {column} 没有有效取值")
    total = len(valid)
    value_counts = valid.value_counts(sort=True)
    counts = {_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {_py(k): float(v) / total for k, v in value_counts.items()}
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": _py(value_counts.index[0]),
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table of a numerical column.

    method: "width" for equal-width bins, "frequency" for equal-frequency bins.
    """
    _check_numeric(df, column)
    try:
        bins = int(bins)
    except (TypeError, ValueError):
        raise ValueError("分箱数必须是整数")
    if bins < 1:
        raise ValueError("分箱数必须大于 0")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须是 width（等宽）或 frequency（等频）")

    counts = categories.value_counts(sort=False)
    intervals = list(counts.index)
    total = int(len(values))
    freq_values = counts.values.astype(int)
    return pd.DataFrame({
        "区间": [str(iv) for iv in intervals],
        "下限": [float(iv.left) for iv in intervals],
        "上限": [float(iv.right) for iv in intervals],
        "频数": freq_values,
        "频率": freq_values / total if total else 0.0,
        "累计频数": np.cumsum(freq_values),
        "累计频率": np.cumsum(freq_values) / total if total else 0.0,
    })


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix of numerical columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须是 pearson 或 spearman")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要 2 个数值字段")
    for column in columns:
        _check_numeric(df, column)
    return df[columns].corr(method=method)
