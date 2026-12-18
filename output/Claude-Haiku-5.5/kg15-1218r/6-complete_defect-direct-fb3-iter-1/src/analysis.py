"""统计分析模块：描述性统计、IQR异常值检测、分布分析与相关性分析。"""
from __future__ import annotations

from typing import Any, Optional

import numpy as np
import pandas as pd
from pandas.api import types as ptypes


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _to_py(value: Any) -> Any:
    """将numpy标量转换为Python原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(values: Any, factor: float = 1.5) -> tuple[float, float]:
    """基于四分位距计算异常值上下界。"""
    s = pd.to_numeric(pd.Series(values), errors="coerce").dropna()
    if s.empty:
        raise ValueError("该字段没有有效的数值数据")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1 - factor * iqr, q3 + factor * iqr


def outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """返回布尔序列，True 表示该行为IQR异常值。"""
    _check_column(df, column)
    num = pd.to_numeric(df[column], errors="coerce")
    lower, upper = iqr_bounds(num)
    mask = (num < lower) | (num > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用IQR算法识别数值字段中的异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column)
    return df[mask.to_numpy()].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """计算描述性统计。

    数值字段返回键：mean, median, std, range, quartiles({"25%","75%"})
    分类字段返回键：counts, frequencies, mode, unique_count
    """
    _check_column(df, column)
    series = df[column]

    is_numeric = ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)
    if is_numeric:
        values = pd.to_numeric(series, errors="coerce").dropna()
        if values.empty:
            raise ValueError("该字段没有有效的数值数据")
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

    non_null = series.dropna()
    counts_series = non_null.value_counts()
    total = int(counts_series.sum())
    counts = {_to_py(k): int(v) for k, v in counts_series.items()}
    frequencies = {
        _to_py(k): (float(v) / total if total else 0.0)
        for k, v in counts_series.items()
    }
    mode = _to_py(counts_series.index[0]) if len(counts_series) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(
    df: pd.DataFrame,
    column: str,
    bins: int = 10,
    method: str = "width",
) -> pd.DataFrame:
    """数值字段频数分布表。

    method: "width" 等宽分箱；"frequency" 等频分箱。
    """
    _check_column(df, column)
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式必须为 width（等宽）或 frequency（等频）")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分组数必须为不小于2的整数")

    values = pd.to_numeric(df[column], errors="coerce").dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据")

    if method == "width":
        categories = pd.cut(values, bins=bins)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")

    counts = categories.value_counts().sort_index()
    total = int(counts.sum())
    if total == 0:
        raise ValueError("分箱后没有有效数据")
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": counts.to_numpy(),
        "频率": (counts.to_numpy() / total).round(4),
        "累计频数": cumulative.to_numpy(),
    })


def correlation_matrix(
    df: pd.DataFrame,
    columns: Optional[list[str]] = None,
    method: str = "pearson",
) -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 可为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman")

    if columns is None:
        data = df.select_dtypes(include="number")
    else:
        for col in columns:
            _check_column(df, col)
        data = df[columns].apply(pd.to_numeric, errors="coerce")

    if data.shape[1] < 2:
        raise ValueError("相关性分析至少需要两个数值字段")
    return data.corr(method=method)
