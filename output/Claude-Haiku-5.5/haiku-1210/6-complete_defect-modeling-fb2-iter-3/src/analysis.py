"""数据分析与异常值处理模块。

包括：IQR 异常值检测与处理、Z-score 标准化、描述性统计、
频数分布（等宽/等频分箱）以及相关系数计算（Pearson/Spearman）。
"""
from typing import Dict, List

import numpy as np
import pandas as pd

from data_io import infer_field_type

OUTLIER_MODES = ("mark", "clip", "median", "delete")
BIN_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")
IQR_MULTIPLIER = 1.5


def _numeric(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    return pd.to_numeric(df[column], errors="coerce")


def _to_native(value):
    if isinstance(value, np.generic):
        return value.item()
    return value


def iqr_bounds(df: pd.DataFrame, column: str) -> Dict[str, float]:
    """计算 IQR 统计量及异常值边界（Q1 - 1.5*IQR，Q3 + 1.5*IQR）。"""
    series = _numeric(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值，无法计算 IQR。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - IQR_MULTIPLIER * iqr,
        "upper": q3 + IQR_MULTIPLIER * iqr,
    }


def _outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    series = _numeric(df, column)
    bounds = iqr_bounds(df, column)
    mask = (series < bounds["lower"]) | (series > bounds["upper"])
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    mask = _outlier_mask(df, column)
    return df[mask].copy()


def mark_outliers(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """新增布尔列标记异常值。"""
    result = df.copy()
    result[f"{column}_is_outlier"] = _outlier_mask(df, column).values
    return result


def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """异常值处理。

    mark：新增异常标记列；clip：截断为 IQR 边界；
    median：替换为非异常值中位数；delete：删除异常记录。
    """
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    if mode == "mark":
        return mark_outliers(df, column)
    mask = _outlier_mask(df, column)
    if mode == "delete":
        return df[~mask].reset_index(drop=True)
    result = df.copy()
    series = _numeric(df, column)
    if mode == "clip":
        bounds = iqr_bounds(df, column)
        result[column] = series.clip(lower=bounds["lower"], upper=bounds["upper"])
    else:
        normal_values = series[~mask].dropna()
        if normal_values.empty:
            raise ValueError("所有值均为异常值，无法计算替换中位数。")
        result[column] = series.mask(mask, float(normal_values.median()))
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化，结果存入新列 <字段>_zscore。"""
    series = _numeric(df, column)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为 0 或没有有效数值，无法进行 Z-score 标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = (series - mean) / std
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值型返回键：mean, median, std, range, quartiles（含 "25%"、"75%"）。
    分类型返回键：counts, frequencies, mode, unique_count。
    """
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    series = df[column]
    if infer_field_type(series) == "numerical":
        values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值。")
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
    non_null = series.dropna()
    value_counts = non_null.value_counts()
    total = int(value_counts.sum())
    counts = {_to_native(k): int(v) for k, v in value_counts.items()}
    frequencies = {_to_native(k): (int(v) / total if total else 0.0)
                   for k, v in value_counts.items()}
    mode = _to_native(value_counts.index[0]) if len(value_counts) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(value_counts)),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bin_count: int = 10) -> pd.DataFrame:
    """数值字段频数分布表（等宽分箱 equal_width / 等频分箱 equal_frequency）。"""
    if method not in BIN_METHODS:
        raise ValueError(f"不支持的分箱方法：{method}")
    if not isinstance(bin_count, int) or bin_count < 1:
        raise ValueError("分箱数必须为正整数。")
    series = _numeric(df, column).dropna()
    if series.empty:
        raise ValueError("该字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bin_count, include_lowest=True)
    else:
        categories = pd.qcut(series, q=bin_count, duplicates="drop")
    counts = categories.value_counts(sort=False)
    rows: List[dict] = []
    for interval, count in counts.items():
        rows.append({
            "lower_bound": float(interval.left),
            "upper_bound": float(interval.right),
            "count": int(count),
        })
    return pd.DataFrame(rows, columns=["lower_bound", "upper_bound", "count"])


def correlation_coefficient(df: pd.DataFrame, column1: str, column2: str,
                            method: str = "pearson") -> float:
    """计算两个数值字段的相关系数（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    pair = pd.DataFrame({"a": _numeric(df, column1), "b": _numeric(df, column2)}).dropna()
    if len(pair) < 2:
        raise ValueError("有效成对数据不足 2 条，无法计算相关系数。")
    value = pair["a"].corr(pair["b"], method=method)
    if pd.isna(value):
        raise ValueError("无法计算相关系数（字段可能为常量）。")
    return float(value)


def correlation_matrix(df: pd.DataFrame, columns: List[str], method: str = "pearson") -> pd.DataFrame:
    """多个数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError(f"不支持的相关系数方法：{method}")
    if len(columns) < 2:
        raise ValueError("计算相关系数矩阵至少需要两个数值字段。")
    numeric = pd.DataFrame({str(c): _numeric(df, c) for c in columns})
    return numeric.corr(method=method)
