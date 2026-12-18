"""Statistical analysis: descriptive statistics, IQR outliers, distributions and correlations."""
import math
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from data_import import coerce_numeric

BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")
IQR_MULTIPLIER = 1.5


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段“{column}”不存在。")


def _numeric_or_raise(df: pd.DataFrame, column: str) -> pd.Series:
    _require_column(df, column)
    values = coerce_numeric(df[column])
    if values is None:
        raise ValueError(f"字段“{column}”不是数值字段，无法执行该分析。")
    return values.astype(float)


def _to_python(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    return value


def compute_iqr_bounds(values: pd.Series) -> Tuple[float, float, float, float]:
    """Return (Q1, Q3, lower bound, upper bound) using the IQR rule."""
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows whose value in column lies outside the IQR bounds."""
    values = _numeric_or_raise(df, column)
    valid = values.dropna()
    if valid.empty:
        return df.iloc[0:0].copy()
    _, _, lower, upper = compute_iqr_bounds(valid)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Numerical column: mean, median, std, range, quartiles.
    Categorical column: counts, frequencies, mode, unique_count."""
    _require_column(df, column)
    series = df[column]
    numeric = coerce_numeric(series)
    if numeric is not None:
        valid = numeric.dropna().astype(float)
        if valid.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
        std = valid.std(ddof=1) if len(valid) > 1 else np.nan
        return {
            "mean": _to_python(valid.mean()),
            "median": _to_python(valid.median()),
            "std": _to_python(std),
            "range": _to_python(valid.max() - valid.min()),
            "quartiles": {
                "25%": _to_python(valid.quantile(0.25)),
                "75%": _to_python(valid.quantile(0.75)),
            },
        }
    valid = series.dropna()
    total = int(valid.shape[0])
    value_counts = valid.value_counts(dropna=True)
    counts = {_to_python(key): int(count) for key, count in value_counts.items()}
    frequencies = {
        _to_python(key): (int(count) / total if total else 0.0)
        for key, count in value_counts.items()
    }
    modes = valid.mode(dropna=True)
    mode = _to_python(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(valid.nunique(dropna=True)),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bins: int = 10) -> pd.DataFrame:
    """Frequency table for a numerical field using equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError(f"不支持的分箱方式“{method}”。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = _numeric_or_raise(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.to_numpy(),
        "频率": counts.to_numpy() / total,
    })
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix between numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法“{method}”。")
    columns = list(columns)
    if len(columns) < 2:
        raise ValueError("相关系数分析至少需要两个数值字段。")
    data = pd.DataFrame({column: _numeric_or_raise(df, column) for column in columns})
    return data.corr(method=method)
