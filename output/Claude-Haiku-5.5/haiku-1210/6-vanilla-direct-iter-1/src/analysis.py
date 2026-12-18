"""Descriptive statistics, IQR outlier detection, distribution analysis and correlation."""

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def is_numeric_series(series):
    return is_numeric_dtype(series) and not is_bool_dtype(series)


def check_numeric_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")


def get_iqr_bounds(series):
    """Return (q1, q3, iqr, lower_bound, upper_bound) using 1.5*IQR rule."""
    clean = pd.to_numeric(series, errors="coerce").dropna()
    if clean.empty:
        nan = float("nan")
        return nan, nan, nan, nan, nan
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, iqr, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value lies outside the IQR bounds."""
    check_numeric_column(df, column)
    series = df[column]
    _, _, _, lower, upper = get_iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def get_descriptive_stats(df, column):
    """Numerical: mean, median, std, range, quartiles.
    Categorical: counts, frequencies, mode, unique_count."""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if is_numeric_series(series):
        clean = series.dropna()
        if clean.empty:
            raise ValueError("该字段没有有效数值。")
        std = float(clean.std()) if len(clean) > 1 else 0.0
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": std,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }
    counts = series.dropna().value_counts(sort=True)
    if counts.empty:
        raise ValueError("该字段没有有效数据。")
    total = int(counts.sum())
    counts_dict = {key: int(value) for key, value in counts.items()}
    frequencies = {key: value / total for key, value in counts_dict.items()}
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": counts.index[0],
        "unique_count": int(len(counts)),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency table of a numeric field using equal-width or equal-frequency binning."""
    check_numeric_column(df, column)
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式：{method}")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数必须是不小于 2 的整数。")
    clean = df[column].dropna()
    if clean.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(clean, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(clean, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    result["频率(%)"] = (result["频数"] / total * 100).round(2) if total else 0.0
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among numeric fields."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("至少选择两个数值字段计算相关系数。")
    for column in columns:
        check_numeric_column(df, column)
    return df[columns].corr(method=method).round(4)
