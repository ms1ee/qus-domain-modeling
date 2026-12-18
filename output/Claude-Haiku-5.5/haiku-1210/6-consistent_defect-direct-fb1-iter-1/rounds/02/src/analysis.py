"""统计分析模块：离群值检测、描述统计与分布分析。"""
from __future__ import annotations

from typing import Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

CATEGORICAL_MAX_DISTINCT = 10
CORRELATION_METHODS = ("pearson", "spearman")


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric_series(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _to_py(value):
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def is_numerical_column(series: pd.Series) -> bool:
    """数值字段：数值类型且唯一值数量大于 10。"""
    return _is_numeric_series(series) and series.dropna().nunique() > CATEGORICAL_MAX_DISTINCT


def is_categorical_column(series: pd.Series) -> bool:
    """分类字段：数值类型且唯一值数量不超过 10。文本字段不视为分类字段。"""
    return _is_numeric_series(series) and series.dropna().nunique() <= CATEGORICAL_MAX_DISTINCT


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """计算 IQR 方法的下界与上界（Q1 - 1.5*IQR, Q3 + 1.5*IQR）。"""
    values = series.dropna().astype(float)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段中的异常值，返回异常记录所在的行。"""
    _ensure_column(df, column)
    if not _is_numeric_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行 IQR 异常检测。")
    series = df[column]
    lower, upper = iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def _numerical_stats(series: pd.Series) -> dict:
    values = series.dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    std = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return {
        "mean": float(values.mean()),
        "median": float(values.median()),
        "std": std,
        "range": float(values.max() - values.min()),
        "quartiles": {"25%": q1, "75%": q3},
    }


def _categorical_stats(series: pd.Series) -> dict:
    values = series.dropna()
    total = len(values)
    counts_series = values.value_counts(sort=True)
    counts = {_to_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {_to_py(k): (int(v) / total if total else 0.0)
                   for k, v in counts_series.items()}
    mode = _to_py(counts_series.index[0]) if not counts_series.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(counts_series.size),
    }


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """计算字段的描述性统计。

    - 数值字段（数值型且唯一值 > 10）：mean, median, std, range, quartiles
    - 分类字段（数值型且唯一值 <= 10）：counts, frequencies, mode, unique_count
    - 日期字段：min, max, unique_count
    - 文本字段：unique_count, mode
    """
    _ensure_column(df, column)
    series = df[column]
    if _is_numeric_series(series):
        if is_categorical_column(series):
            return _categorical_stats(series)
        return _numerical_stats(series)
    values = series.dropna()
    if ptypes.is_datetime64_any_dtype(series):
        if values.empty:
            return {"min": None, "max": None, "unique_count": 0}
        return {
            "min": values.min().isoformat(),
            "max": values.max().isoformat(),
            "unique_count": int(values.nunique()),
        }
    modes = values.mode()
    mode = _to_py(modes.iloc[0]) if not modes.empty else None
    return {"unique_count": int(values.nunique()), "mode": mode}


def frequency_distribution(df: pd.DataFrame, column, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """生成数值字段的频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    _ensure_column(df, column)
    if not _is_numeric_series(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    if bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(values, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": counts.values / total if total else np.zeros(len(counts)),
        "累计频数": cumulative.values.astype(int),
    })


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 可选 pearson 或 spearman。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    if columns is None:
        numeric = df.select_dtypes(include="number")
    else:
        for col in columns:
            _ensure_column(df, col)
            if not _is_numeric_series(df[col]):
                raise ValueError(f"字段 {col} 不是数值型字段。")
        numeric = df[list(columns)]
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return numeric.corr(method=method).round(4)
