"""Descriptive statistics, distribution analysis, outlier detection and correlation."""

from typing import Any, Tuple

import pandas as pd

BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _ensure_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_values(df: pd.DataFrame, column: Any) -> pd.Series:
    _ensure_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有可用的数值数据")
    return values


def iqr_bounds(df: pd.DataFrame, column: Any) -> Tuple[float, float]:
    """Return (lower, upper) IQR outlier bounds: Q1 - 1.5*IQR and Q3 + 1.5*IQR."""
    values = _numeric_values(df, column)
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in column is an IQR outlier."""
    lower, upper = iqr_bounds(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    mask = (values < lower) | (values > upper)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """Descriptive statistics for a numerical or categorical column.

    Numerical keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical keys: counts, frequencies, mode, unique_count.
    """
    _ensure_column(df, column)
    series = df[column]
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 {column} 没有有效数值")
        quartiles = values.quantile([0.25, 0.75])
        std = float(values.std()) if len(values) > 1 else 0.0
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": std,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(quartiles.iloc[0]),
                "75%": float(quartiles.iloc[1]),
            },
        }

    texts = series.dropna().astype(str)
    if texts.empty:
        raise ValueError(f"字段 {column} 没有有效数据")
    counts = texts.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bins: int = 10) -> pd.DataFrame:
    """Frequency distribution table with equal-width or equal-frequency binning."""
    if method not in BINNING_METHODS:
        raise ValueError("无效的分箱方式")
    if bins < 2:
        raise ValueError("分箱数量至少为 2")
    values = _numeric_values(df, column)
    if method == "equal_width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total if total else 0.0,
    })


def correlation_coefficient(df: pd.DataFrame, column_a: str, column_b: str,
                            method: str = "pearson") -> float:
    """Correlation coefficient between two numerical fields (pearson or spearman)."""
    if method not in CORRELATION_METHODS:
        raise ValueError("无效的相关系数方法")
    _ensure_column(df, column_a)
    _ensure_column(df, column_b)
    if column_a == column_b:
        raise ValueError("请选择两个不同的字段")
    pair = pd.DataFrame({
        "a": pd.to_numeric(df[column_a], errors="coerce"),
        "b": pd.to_numeric(df[column_b], errors="coerce"),
    }).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本量不足（至少需要 3 组成对的数值）")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("无法计算相关系数（字段可能为常数）")
    return float(value)


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """Correlation matrix of all numerical fields."""
    if method not in CORRELATION_METHODS:
        raise ValueError("无效的相关系数方法")
    numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数矩阵")
    return numeric.corr(method=method)
