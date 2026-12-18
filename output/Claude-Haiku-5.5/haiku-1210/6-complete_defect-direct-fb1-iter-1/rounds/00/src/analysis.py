"""Statistical analysis, outlier detection, normalization and distribution utilities."""
from __future__ import annotations

import re
import warnings
from datetime import date, datetime
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

OUTLIER_ACTIONS = ("mark", "remove", "median", "clip")
CORRELATION_METHODS = ("pearson", "spearman")
DISTRIBUTION_METHODS = ("width", "frequency")

_DATE_HINT = re.compile(r"\d{1,4}\s*[-/.年]\s*\d{1,2}")


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def _to_python(value: Any) -> Any:
    """Convert numpy scalars to native Python objects."""
    if isinstance(value, np.generic):
        return value.item()
    return value


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Return the column as float; non-convertible values become NaN."""
    series = df[column]
    if pd.api.types.is_bool_dtype(series):
        return series.astype(float)
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    return pd.to_numeric(series, errors="coerce")


def infer_column_type(series: pd.Series) -> str:
    """Infer the business type of a column: 'numerical', 'categorical' or 'date'."""
    if pd.api.types.is_bool_dtype(series):
        return "categorical"
    if pd.api.types.is_numeric_dtype(series):
        return "numerical"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "categorical"
    if all(isinstance(v, (datetime, date)) for v in non_null):
        return "date"
    if all(isinstance(v, (int, float, np.number)) and not isinstance(v, bool) for v in non_null):
        return "numerical"
    if not all(isinstance(v, str) for v in non_null):
        return "categorical"
    sample = non_null.head(200)
    if not all(_DATE_HINT.search(v) for v in sample):
        return "categorical"
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
    except (ValueError, TypeError):
        return "categorical"
    return "date" if parsed.notna().all() else "categorical"


def iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float]:
    """Return the (lower, upper) IQR outlier boundaries of a numerical column."""
    _require_column(df, column)
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效的数值，无法计算 IQR")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column keys: counts, frequencies, mode, unique_count.
    Date column keys: min, max, range, unique_count (as text).
    """
    _require_column(df, column)
    col_type = infer_column_type(df[column])

    if col_type == "numerical":
        values = _numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError("字段没有有效数值，无法计算统计量")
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

    if col_type == "date":
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            dates = pd.to_datetime(df[column].dropna(), errors="coerce").dropna()
        if dates.empty:
            raise ValueError("字段没有有效日期，无法计算统计量")
        return {
            "min": str(dates.min()),
            "max": str(dates.max()),
            "range": str(dates.max() - dates.min()),
            "unique_count": int(df[column].nunique()),
        }

    values = df[column].dropna()
    total = len(values)
    counts = values.value_counts(sort=True)
    counts_dict = {_to_python(k): int(v) for k, v in counts.items()}
    frequencies = {_to_python(k): (int(v) / total) for k, v in counts.items()} if total else {}
    mode = _to_python(counts.index[0]) if not counts.empty else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(values.nunique()),
    }


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column lies outside the IQR bounds."""
    lower, upper = iqr_bounds(df, column)
    values = _numeric_series(df, column)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Add a Z-score normalized column named '<column>_zscore'."""
    _require_column(df, column)
    values = _numeric_series(df, column)
    if values.dropna().empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法进行 Z-score 标准化")
    mean = values.mean()
    std = values.std()
    result = df.copy()
    if pd.isna(std) or std == 0:
        scaled = pd.Series(np.where(values.isna(), np.nan, 0.0), index=df.index)
    else:
        scaled = (values - mean) / std
    result[f"{column}_zscore"] = scaled
    return result


def handle_outliers(df: pd.DataFrame, column: str, action: str) -> pd.DataFrame:
    """Handle IQR outliers.

    action:
      mark   - add boolean column '<column>_outlier'
      remove - delete outlier rows
      median - replace outliers with the column median
      clip   - clip values to the IQR boundaries
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式: {action}")
    lower, upper = iqr_bounds(df, column)
    values = _numeric_series(df, column)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = mask
    elif action == "remove":
        result = result[~mask].copy()
    elif action == "median":
        median = values.median()
        result[column] = values.where(~mask, median)
    else:
        result[column] = values.clip(lower, upper)
    return result


def frequency_distribution(df: pd.DataFrame, column: str, bins: int, method: str) -> pd.DataFrame:
    """Frequency distribution table of a numerical column.

    method 'width': equal-width bins (pd.cut).
    method 'frequency': equal-frequency bins (pd.qcut).
    """
    if method not in DISTRIBUTION_METHODS:
        raise ValueError(f"不支持的分箱方式: {method}")
    if bins < 2:
        raise ValueError("分箱数量至少为 2")
    values = _numeric_series(df, column).dropna()
    if values.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts().sort_index()
    total = int(counts.sum())
    table = pd.DataFrame({
        "interval": [str(i) for i in counts.index],
        "count": counts.values.astype(int),
    })
    table["frequency"] = table["count"] / total if total else 0.0
    table["cumulative_count"] = table["count"].cumsum()
    table["cumulative_frequency"] = table["cumulative_count"] / total if total else 0.0
    return table


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numerical columns (Pearson or Spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法: {method}")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要选择两个字段")
    for col in columns:
        _require_column(df, col)
    data = pd.DataFrame({col: _numeric_series(df, col) for col in columns})
    return data.corr(method=method)
