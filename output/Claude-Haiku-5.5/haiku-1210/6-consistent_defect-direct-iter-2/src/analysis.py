"""统计分析模块：描述性统计、异常值检测、Z-score、频数分布与相关系数。"""
from __future__ import annotations

from typing import Any, Dict, Sequence, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

from src.data_loader import CATEGORICAL_MAX_DISTINCT

IQR_MULTIPLIER = 1.5
BIN_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "clip", "median", "nan")


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    _require_column(df, column)
    series = df[column]
    if not _is_numeric(series):
        raise ValueError(f"字段 '{column}' 不是数值型字段。")
    return series.astype(float)


def _py(value: Any) -> Any:
    return value.item() if hasattr(value, "item") else value


def is_numerical_for_stats(series: pd.Series) -> bool:
    """数值字段且唯一值数量大于阈值时视为数值型统计字段，否则为分类字段。"""
    return _is_numeric(series) and int(series.nunique(dropna=True)) > CATEGORICAL_MAX_DISTINCT


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回 mean/median/std/range/quartiles（std 为样本标准差）；
    分类字段返回 counts/frequencies/mode/unique_count。
    """
    _require_column(df, column)
    series = df[column]
    if is_numerical_for_stats(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 没有有效数值。")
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
    non_null = series.dropna()
    if non_null.empty:
        raise ValueError(f"字段 '{column}' 没有有效取值。")
    value_counts = non_null.value_counts()
    total = int(value_counts.sum())
    counts = {_py(k): int(v) for k, v in value_counts.items()}
    frequencies = {_py(k): (int(v) / total if total else 0.0) for k, v in value_counts.items()}
    modes = non_null.mode()
    mode = _py(modes.iloc[0]) if not modes.empty else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(non_null.nunique()),
    }


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """IQR 算法边界：[Q1 - 1.5*IQR, Q3 + 1.5*IQR]。"""
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score 标准化（总体标准差）。标准差为 0 时结果全部为 0（保留缺失值）。"""
    mean = float(series.mean())
    std = float(series.std(ddof=0))
    if np.isnan(std) or std == 0:
        return (series - mean) * 0.0
    return (series - mean) / std


def _check_threshold(threshold: float) -> None:
    if threshold is None or not threshold > 0:
        raise ValueError("Z-score 阈值必须大于 0。")


def zscore_bounds(series: pd.Series, threshold: float) -> Tuple[float, float]:
    _check_threshold(threshold)
    mean = float(series.mean())
    std = float(series.std(ddof=0))
    return mean - threshold * std, mean + threshold * std


def _outlier_bounds(series: pd.Series, method: str, threshold: float) -> Tuple[float, float]:
    if method == "iqr":
        return iqr_bounds(series)
    if method == "zscore":
        return zscore_bounds(series, threshold)
    raise ValueError("不支持的异常值检测方法。")


def _outlier_mask(series: pd.Series, method: str, threshold: float) -> pd.Series:
    lower, upper = _outlier_bounds(series, method, threshold)
    return ((series < lower) | (series > upper)).fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的记录。"""
    series = _numeric_series(df, column)
    mask = _outlier_mask(series, "iqr", 0.0)
    return df[mask.to_numpy()].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score 异常检测：|z| > threshold 的记录视为异常值。"""
    _check_threshold(threshold)
    series = _numeric_series(df, column)
    z_scores = zscore_series(series)
    mask = (z_scores.abs() > threshold).fillna(False).astype(bool)
    return df[mask.to_numpy()].copy()


def add_zscore_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """返回新增 '<字段>_zscore' 列的 DataFrame（Z-score 标准化转换）。"""
    series = _numeric_series(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(series)
    return result


def mark_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                  threshold: float = 3.0) -> pd.DataFrame:
    """新增 '<字段>_is_outlier' 标记列，异常值为 True。"""
    series = _numeric_series(df, column)
    mask = _outlier_mask(series, method, threshold)
    result = df.copy()
    result[f"{column}_is_outlier"] = mask.to_numpy()
    return result


def treat_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                   action: str = "mark", threshold: float = 3.0) -> pd.DataFrame:
    """异常值处理。

    action: mark（标记）、clip（截断为边界值）、median（替换为中位数）、nan（替换为空值）。
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError("不支持的异常值处理方式。")
    if method not in OUTLIER_METHODS:
        raise ValueError("不支持的异常值检测方法。")
    if action == "mark":
        return mark_outliers(df, column, method, threshold)
    series = _numeric_series(df, column)
    result = df.copy()
    if action == "clip":
        lower, upper = _outlier_bounds(series, method, threshold)
        result[column] = series.clip(lower=lower, upper=upper)
        return result
    mask = _outlier_mask(series, method, threshold)
    if action == "median":
        result[column] = series.mask(mask, float(series.median()))
    else:
        result[column] = series.mask(mask, np.nan)
    return result


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "equal_width") -> pd.DataFrame:
    """数值字段频数分布表（等宽分箱或等频分箱）。"""
    if method not in BIN_METHODS:
        raise ValueError("不支持的分箱方式。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量必须为不小于 2 的整数。")
    series = _numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 '{column}' 没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "interval": [str(interval) for interval in counts.index],
        "count": counts.to_numpy().astype(int),
        "ratio": (counts / total).to_numpy().astype(float) if total else np.zeros(len(counts)),
        "cumulative_count": cumulative.to_numpy().astype(int),
    })


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str],
                       method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    cols = list(columns)
    if len(cols) < 2:
        raise ValueError("计算相关系数至少需要两个数值字段。")
    frame = pd.DataFrame({column: _numeric_series(df, column) for column in cols})
    return frame.corr(method=method)
