"""Descriptive statistics, frequency distribution, correlation and outlier detection."""

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from ..data_processor.cleaning import iqr_outlier_mask

DIST_METHODS = ("width", "frequency")
CORR_METHODS = ("pearson", "spearman")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric(series):
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _py(value):
    if isinstance(value, np.generic):
        return value.item()
    return value


def detect_outliers_iqr(df, column):
    """Return the rows of df whose value in column is an IQR outlier."""
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段。")
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask].copy()


def get_descriptive_stats(df, column):
    """Descriptive statistics.

    Numerical column: keys mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column: keys counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段“{column}”没有有效数值。")
        std = float(values.std()) if len(values) > 1 else 0.0
        if pd.isna(std):
            std = 0.0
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
    counts = counts[counts > 0]
    total = int(counts.sum())
    count_dict = {_py(k): int(v) for k, v in counts.items()}
    freq_dict = {k: (v / total if total else 0.0) for k, v in count_dict.items()}
    mode = _py(values.mode().iloc[0]) if not values.empty else None
    return {
        "counts": count_dict,
        "frequencies": freq_dict,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df, column, bins=10, method="width"):
    """Frequency distribution table for a numerical column.

    method: 'width' (equal-width bins) or 'frequency' (equal-frequency bins).
    """
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError("频数分布仅适用于数值字段。")
    if method not in DIST_METHODS:
        raise ValueError("分箱方式无效，可选：width（等宽）、frequency（等频）。")
    if not isinstance(bins, int) or isinstance(bins, bool) or bins < 2:
        raise ValueError("分箱数应为不小于2的整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值。")

    if method == "width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())

    table = pd.DataFrame({
        "interval": [str(i) for i in counts.index],
        "count": counts.values.astype(int),
    })
    table["frequency"] = (table["count"] / total).round(4) if total else 0.0
    table["cumulative_count"] = table["count"].cumsum()
    table["cumulative_frequency"] = (table["cumulative_count"] / total).round(4) if total else 0.0
    return table


def correlation_matrix(df, columns=None, method="pearson"):
    """Correlation coefficient matrix between numerical fields (pearson or spearman)."""
    if method not in CORR_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    if columns is None:
        cols = [c for c in df.columns if _is_numeric(df[c])]
    else:
        cols = list(columns)
        for c in cols:
            _check_column(df, c)
            if not _is_numeric(df[c]):
                raise ValueError(f"字段“{c}”不是数值字段。")
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[cols].astype(float).corr(method=method).round(4)
