"""Outlier detection, normalization, descriptive statistics and distribution analysis."""
import numpy as np
import pandas as pd
from pandas.api import types as ptypes


def _is_numeric(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df, column):
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")


def iqr_bounds(series):
    """Return (lower_bound, upper_bound) using the 1.5 * IQR rule."""
    valid = pd.Series(series).dropna().astype(float)
    if valid.empty:
        return float("nan"), float("nan")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    _require_numeric(df, column)
    series = df[column]
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    return df.loc[mask].copy()


def zscore_normalize(df, column):
    """Add a Z-score normalized column named '<column>_zscore'."""
    _require_numeric(df, column)
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0或有效样本不足，无法进行Z-score标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = (series - mean) / std
    return result


def handle_outliers(df, column, method="mark"):
    """Handle IQR outliers.

    method: 'mark' (add boolean marker column), 'clip' (cap to IQR bounds),
            'median' (replace with median), 'nan' (replace with missing value).
    """
    _require_numeric(df, column)
    series = df[column].astype(float)
    lower, upper = iqr_bounds(series)
    mask = (series < lower) | (series > upper)
    result = df.copy()
    if method == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif method == "clip":
        result[column] = series.clip(lower, upper)
    elif method == "median":
        result[column] = series.mask(mask, series.median())
    elif method == "nan":
        result[column] = series.mask(mask)
    else:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    return result


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical column: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        clean = series.dropna().astype(float)
        if clean.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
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

    clean = series.dropna()
    if clean.empty:
        raise ValueError(f"字段 '{column}' 没有有效值。")
    if ptypes.is_datetime64_any_dtype(clean):
        clean = clean.dt.strftime("%Y-%m-%d")
    counts = clean.value_counts()
    total = int(counts.sum())
    counts_dict = {k: int(v) for k, v in counts.items()}
    frequencies = {k: round(int(v) / total, 4) for k, v in counts.items()}
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": counts.index[0],
        "unique_count": int(clean.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table with equal-width ('width') or equal-frequency ('freq') bins."""
    _require_numeric(df, column)
    if int(bins) < 1:
        raise ValueError("分箱数量必须大于 0。")
    series = df[column].dropna().astype(float)
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "width":
        categories = pd.cut(series, bins=int(bins))
    elif method == "freq":
        categories = pd.qcut(series, q=int(bins), duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = (table["频数"] / total).round(4) if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df, columns, method="pearson"):
    """Correlation coefficient matrix among numeric columns (pearson or spearman)."""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    for col in columns:
        _require_numeric(df, col)
    return df[list(columns)].corr(method=method).round(4)
