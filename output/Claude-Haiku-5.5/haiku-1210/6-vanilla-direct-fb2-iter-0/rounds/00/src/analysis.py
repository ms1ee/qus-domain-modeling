"""统计分析模块：描述性统计、IQR 异常值检测、频数分布与相关系数计算。"""
from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd


def is_numeric_column(series: pd.Series) -> bool:
    """判断字段是否为数值字段（布尔字段视为分类字段）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段。")


def _native(value):
    """将 numpy / 日期类型转换为可序列化的 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, dt.date):
        return str(value)
    return value


def iqr_bounds(series: pd.Series) -> tuple[float, float, float, float]:
    """计算 IQR 统计量，返回 (Q1, Q3, 下界, 上界)。"""
    values = series.dropna().astype(float)
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的记录。"""
    _require_numeric(df, column)
    series = df[column]
    _, _, low, high = iqr_bounds(series)
    mask = (series < low) | (series > high)
    mask = mask.fillna(False).astype(bool)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。
    数值字段：mean, median, std, range, quartiles({"25%", "75%"})。
    分类字段：counts, frequencies, mode, unique_count。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if is_numeric_column(series):
        values = series.dropna().astype(float)
        if values.empty:
            return {
                "mean": None,
                "median": None,
                "std": None,
                "range": None,
                "quartiles": {"25%": None, "75%": None},
            }
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std()) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }

    values = series.dropna()
    counts = values.value_counts(sort=True)
    total = int(counts.sum())
    keys = [_native(k) for k in counts.index]
    count_values = [int(c) for c in counts.values]
    return {
        "counts": dict(zip(keys, count_values)),
        "frequencies": {k: (c / total if total else 0.0) for k, c in zip(keys, count_values)},
        "mode": keys[0] if keys else None,
        "unique_count": len(keys),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10, method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method: width（等宽分箱）或 frequency（等频分箱）。"""
    _require_numeric(df, column)
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，请选择 width 或 frequency。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    freq = counts / total if total else counts * 0.0
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.values.astype(int),
        "频率": freq.values,
        "累计频数": counts.cumsum().values.astype(int),
        "累计频率": freq.cumsum().values,
    })


def correlation_matrix(df: pd.DataFrame, columns: list | None = None, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman。")
    if columns:
        for col in columns:
            _require_numeric(df, col)
        numeric = df[list(columns)]
    else:
        numeric = df.select_dtypes(include="number")
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return numeric.corr(method=method)
