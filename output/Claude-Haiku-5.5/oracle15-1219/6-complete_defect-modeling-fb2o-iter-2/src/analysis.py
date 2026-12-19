"""Statistical analysis functions: descriptive statistics, IQR outliers,
frequency distributions, correlations and field type inference."""
from __future__ import annotations

import warnings
from typing import Any

import numpy as np
import pandas as pd

NUMERIC_TYPE = "数值型"
DATE_TYPE = "日期型"
CATEGORICAL_TYPE = "分类型"

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")


def _get_column(df: pd.DataFrame, column: str) -> pd.Series:
    if not isinstance(df, pd.DataFrame):
        raise ValueError("输入数据必须是 DataFrame")
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    return df[column]


def _to_python(value: Any) -> Any:
    if isinstance(value, np.generic):
        return value.item()
    return value


def is_numeric_column(series: pd.Series) -> bool:
    """Return True if the column is numerical (numeric dtype or mostly numeric values)."""
    if pd.api.types.is_bool_dtype(series) or pd.api.types.is_datetime64_any_dtype(series):
        return False
    if pd.api.types.is_numeric_dtype(series):
        return True
    non_null = series.dropna()
    if non_null.empty:
        return False
    converted = pd.to_numeric(non_null, errors="coerce")
    return bool(converted.notna().mean() >= 0.95)


def is_date_column(series: pd.Series) -> bool:
    """Return True if the column is a date column (datetime dtype or mostly parseable dates)."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        return False
    non_null = series.dropna()
    if non_null.empty or is_numeric_column(series):
        return False
    sample = non_null.head(200).astype(str)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(sample, errors="coerce")
    except (ValueError, TypeError, OverflowError):
        return False
    return bool(parsed.notna().mean() >= 0.9)


def infer_field_type(series: pd.Series) -> str:
    """Infer field type label: 数值型 / 日期型 / 分类型."""
    if is_numeric_column(series):
        return NUMERIC_TYPE
    if is_date_column(series):
        return DATE_TYPE
    return CATEGORICAL_TYPE


def _numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    series = _get_column(df, column)
    if not is_numeric_column(series):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行该分析")
    return pd.to_numeric(series, errors="coerce").astype(float)


def iqr_bounds(df: pd.DataFrame, column: str) -> tuple[float, float]:
    """Return the IQR lower and upper outlier bounds (Q1-1.5*IQR, Q3+1.5*IQR)."""
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    lower, upper = iqr_bounds(df, column)
    numeric = _numeric_values(df, column)
    mask = (numeric < lower) | (numeric > upper)
    return df.loc[mask.fillna(False).astype(bool)]


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles {"25%", "75%"}.
    Categorical column keys: counts, frequencies, mode, unique_count.
    """
    series = _get_column(df, column)
    if is_numeric_column(series):
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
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
    counts = series.dropna().value_counts()
    if counts.empty:
        raise ValueError(f"字段 {column} 没有有效取值")
    total = int(counts.sum())
    return {
        "counts": {_to_python(k): int(v) for k, v in counts.items()},
        "frequencies": {_to_python(k): float(v) / total for k, v in counts.items()},
        "mode": _to_python(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table with equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效，请选择等宽或等频")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于2的整数")
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total,
    })
    result["累计频数"] = result["频数"].cumsum()
    return result


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """Correlation coefficient matrix among numerical columns."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段")
    numeric = pd.DataFrame({c: _numeric_values(df, c) for c in columns})
    return numeric.corr(method=method)


def correlation_coefficient(df: pd.DataFrame, column_a: str, column_b: str,
                            method: str = "pearson") -> float:
    """Correlation coefficient between two numerical columns (rows with missing values dropped)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman")
    numeric = pd.DataFrame({
        column_a: _numeric_values(df, column_a),
        column_b: _numeric_values(df, column_b),
    }).dropna()
    if len(numeric) < 3:
        raise ValueError("有效样本数不足，无法计算相关系数")
    return float(numeric[column_a].corr(numeric[column_b], method=method))
