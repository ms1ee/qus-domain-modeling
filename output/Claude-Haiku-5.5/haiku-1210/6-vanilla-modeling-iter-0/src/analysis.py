"""Statistical analysis: descriptive statistics, IQR outliers, distributions, correlations and missing-value statistics."""

from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from utils import is_numeric_series

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


@dataclass
class Bin:
    lower_bound: float
    upper_bound: float
    frequency: int


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _to_numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def iqr_bounds(numeric: pd.Series) -> Tuple[float, float]:
    """Return lower and upper outlier fences computed with the IQR rule (1.5 * IQR)."""
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def zscore_values(numeric: pd.Series) -> pd.Series:
    """Return Z-scores of a numeric series (population standard deviation)."""
    std = numeric.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为0或有效数据不足，无法计算Z-score。")
    return (numeric - numeric.mean()) / std


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Return the rows of df whose value in `column` lies outside the IQR fences."""
    _check_column(df, column)
    numeric = _to_numeric(df[column])
    valid = numeric.dropna()
    if valid.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    lower, upper = iqr_bounds(valid)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """Descriptive statistics.

    Numerical column keys: mean, median, std, range, quartiles ({"25%", "75%"}).
    Categorical column keys: counts, frequencies, mode, unique_count.
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        values = _to_numeric(series).dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
        std = values.std()
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(std) if pd.notna(std) else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    non_null = series.dropna()
    total = len(non_null)
    counts = non_null.value_counts()
    counts_dict = {key: int(val) for key, val in counts.items()}
    frequencies = {key: (int(val) / total if total else 0.0) for key, val in counts.items()}
    mode = counts.index[0] if total > 0 else None
    return {
        "counts": counts_dict,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "width", bin_count: int = 10) -> List[Bin]:
    """Frequency distribution of a numerical field using equal-width or equal-frequency binning."""
    _check_column(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效，应为 width（等宽）或 frequency（等频）。")
    if bin_count < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = _to_numeric(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 '{column}' 没有可用的数值数据。")
    if method == "width":
        counts, edges = np.histogram(values.to_numpy(), bins=bin_count)
    else:
        edges = np.unique(values.quantile(np.linspace(0, 1, bin_count + 1)).to_numpy())
        if len(edges) < 2:
            raise ValueError("数据取值过于集中，无法进行等频分箱。")
        counts, edges = np.histogram(values.to_numpy(), bins=edges)
    return [
        Bin(float(edges[i]), float(edges[i + 1]), int(counts[i]))
        for i in range(len(counts))
    ]


def bins_to_table(bins: List[Bin]) -> pd.DataFrame:
    return pd.DataFrame(
        [{"下限": b.lower_bound, "上限": b.upper_bound, "频数": b.frequency} for b in bins],
        columns=["下限", "上限", "频数"],
    )


def correlation(df: pd.DataFrame, first: str, second: str, method: str = "pearson") -> float:
    """Correlation coefficient between two numerical fields (pearson or spearman)."""
    _check_column(df, first)
    _check_column(df, second)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    x = _to_numeric(df[first])
    y = _to_numeric(df[second])
    mask = x.notna() & y.notna()
    if mask.sum() < 2:
        raise ValueError("有效成对数据不足两条，无法计算相关系数。")
    value = x[mask].corr(y[mask], method=method)
    if pd.isna(value):
        raise ValueError("字段标准差为0，无法计算相关系数。")
    return float(value)


def correlation_matrix(df: pd.DataFrame, columns: List[str], method: str = "pearson") -> pd.DataFrame:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    for column in columns:
        _check_column(df, column)
    numeric = pd.DataFrame({column: _to_numeric(df[column]) for column in columns})
    return numeric.corr(method=method)


def missing_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """Missing-value statistics by field and by record."""
    total_records = len(df)
    rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        rate = missing / total_records if total_records else 0.0
        rows.append({"字段": str(column), "缺失数量": missing, "缺失比例": rate})
    fields = pd.DataFrame(rows, columns=["字段", "缺失数量", "缺失比例"])
    records_with_missing = int(df.isna().any(axis=1).sum()) if total_records else 0
    total_missing_cells = int(df.isna().sum().sum())
    return {
        "fields": fields,
        "total_records": total_records,
        "records_with_missing": records_with_missing,
        "record_missing_ratio": (records_with_missing / total_records) if total_records else 0.0,
        "total_missing_cells": total_missing_cells,
    }
