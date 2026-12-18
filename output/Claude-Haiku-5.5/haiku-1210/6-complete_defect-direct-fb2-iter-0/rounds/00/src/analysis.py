"""统计分析模块：异常值检测、标准化、描述性统计、分布与相关性分析。"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

HANDLE_MODES = ("mark", "replace", "delete")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    s = df[column]
    if ptypes.is_bool_dtype(s) or not ptypes.is_numeric_dtype(s):
        raise ValueError(f"字段 '{column}' 不是数值字段。")
    return pd.Series(s.to_numpy(dtype="float64", na_value=np.nan), index=s.index)


def _py(value: Any) -> Any:
    """将 numpy / pandas 类型转换为 Python 原生类型，便于展示与保存。"""
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, pd.Timestamp):
        return str(value)
    return value


# ---------------------------------------------------------------- 异常值

def outlier_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float, float, float]:
    """返回 IQR 方法的 (Q1, Q3, 下界, 上界)。"""
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    q1 = float(s.quantile(0.25))
    q3 = float(s.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def _outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    s = _numeric_series(df, column)
    _, _, lo, hi = outlier_bounds(df, column)
    return s.notna() & ((s < lo) | (s > hi))


def detect_outliers_iqr(df, column) -> pd.DataFrame:
    """使用 IQR 算法识别异常值，返回异常值所在的行。"""
    mask = _outlier_mask(df, column)
    return df[mask.to_numpy()].copy()


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 总体标准差。标准差为 0 时返回 0。"""
    s = _numeric_series(df, column)
    mean = s.mean()
    std = s.std(ddof=0)
    if pd.isna(std) or std == 0:
        return s * 0.0
    return (s - mean) / std


def handle_outliers(df: pd.DataFrame, column: str, mode: str = "mark") -> pd.DataFrame:
    """异常值处理。

    mark：新增异常标记列；replace：将异常值替换为边界值（缩尾）；delete：删除异常记录。
    """
    if mode not in HANDLE_MODES:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    mask = _outlier_mask(df, column)
    _, _, lo, hi = outlier_bounds(df, column)
    if mode == "mark":
        result = df.copy()
        result[f"{column}_异常标记"] = mask.to_numpy()
        return result
    if mode == "replace":
        result = df.copy()
        result[column] = _numeric_series(df, column).clip(lo, hi)
        return result
    return df[~mask.to_numpy()].copy().reset_index(drop=True)


# ---------------------------------------------------------------- 描述性统计

def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """数值字段返回 mean/median/std/range/quartiles；分类字段返回 counts/frequencies/mode/unique_count。"""
    _check_column(df, column)
    s = df[column]
    if ptypes.is_numeric_dtype(s) and not ptypes.is_bool_dtype(s):
        values = _numeric_series(df, column).dropna()
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {
                "25%": float(values.quantile(0.25)),
                "75%": float(values.quantile(0.75)),
            },
        }
    valid = s.dropna()
    total = int(len(valid))
    value_counts = valid.value_counts()
    counts = {_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {_py(k): (float(v) / total if total else 0.0) for k, v in value_counts.items()}
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(valid.nunique()),
    }


# ---------------------------------------------------------------- 分布与相关性

def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """数值字段频数分布表。method：width（等宽分箱）或 frequency（等频分箱）。"""
    s = _numeric_series(df, column).dropna()
    if s.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if bins < 2:
        raise ValueError("分箱数至少为 2。")
    if method == "width":
        cats = pd.cut(s, bins=bins)
    elif method == "frequency":
        cats = pd.qcut(s, q=bins, duplicates="drop")
    else:
        raise ValueError(f"不支持的分箱方式：{method}")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    table = pd.DataFrame({
        "区间": [str(i) for i in counts.index],
        "频数": counts.values.astype(int),
    })
    table["频率"] = (table["频数"] / total).round(4) if total else 0.0
    table["累计频数"] = table["频数"].cumsum()
    return table


def correlation_matrix(df: pd.DataFrame, columns: List[Any], method: str = "pearson") -> pd.DataFrame:
    """计算数值字段间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("相关性分析至少需要两个数值字段。")
    sub = pd.DataFrame({c: _numeric_series(df, c) for c in columns})
    return sub.corr(method=method)
