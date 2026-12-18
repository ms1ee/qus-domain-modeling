"""统计分析模块：IQR 异常值检测、Z-score 标准化、描述性统计、频数分布与相关系数。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd

HANDLING_METHODS = ("mark", "clip", "median", "remove")
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


@dataclass
class CorrelationResult:
    """相关系数结果。"""

    method: str
    coefficient: float


def _numeric_column(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series):
        raise ValueError(f"字段“{column}”不是数值字段。")
    return series


def iqr_bounds(df: pd.DataFrame, column: str) -> Dict[str, float]:
    """计算 IQR 统计量与异常值边界（1.5 倍 IQR 规则）。"""
    series = _numeric_column(df, column).dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有有效数值。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return {
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
        "lower": q1 - 1.5 * iqr,
        "upper": q3 + 1.5 * iqr,
    }


def outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """返回布尔序列，True 表示该行为异常值。"""
    series = _numeric_column(df, column).astype(float)
    bounds = iqr_bounds(df, column)
    mask = (series < bounds["lower"]) | (series > bounds["upper"])
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段的异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column)
    return df.loc[mask].copy()


def handle_outliers(df: pd.DataFrame, column: str, handling: str) -> pd.DataFrame:
    """异常值处理：mark 标记、clip 截断为边界、median 替换为中位数、remove 删除。"""
    if handling not in HANDLING_METHODS:
        raise ValueError("不支持的异常值处理方式。")
    mask = outlier_mask(df, column)
    bounds = iqr_bounds(df, column)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_is_outlier"] = mask.values
    elif handling == "clip":
        result[column] = result[column].astype(float).clip(lower=bounds["lower"], upper=bounds["upper"])
    elif handling == "median":
        median = float(result[column].median())
        result[column] = result[column].astype(float).mask(mask.values, median)
    else:
        result = result.loc[~mask.values].reset_index(drop=True)
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化，新增列 <字段名>_zscore。"""
    series = _numeric_column(df, column).astype(float)
    if series.dropna().empty:
        raise ValueError("该字段没有有效数值。")
    mean = float(series.mean())
    std = float(series.std(ddof=0))
    result = df.copy()
    if not np.isfinite(std) or std == 0:
        result[f"{column}_zscore"] = 0.0
    else:
        result[f"{column}_zscore"] = (series - mean) / std
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回：mean, median, std, range, quartiles({"25%", "75%"})。
    分类字段返回：counts, frequencies, mode, unique_count。
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if pd.api.types.is_numeric_dtype(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("该字段没有有效数值。")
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
    values = series.dropna()
    if values.empty:
        raise ValueError("该字段没有有效数据。")
    counts = values.value_counts()
    total = int(counts.sum())
    return {
        "counts": {k: int(v) for k, v in counts.items()},
        "frequencies": {k: float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(
    df: pd.DataFrame, column: str, method: str = "equal_width", bins: int = 10
) -> pd.DataFrame:
    """数值字段频数分布表，支持等宽分箱（equal_width）与等频分箱（equal_frequency）。"""
    if method not in BINNING_METHODS:
        raise ValueError("不支持的分箱方式。")
    if not isinstance(bins, int) or bins < 2:
        raise ValueError("分箱数量至少为 2。")
    values = _numeric_column(df, column).dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    result = pd.DataFrame(
        {
            "interval": [str(i) for i in counts.index],
            "count": counts.values.astype(int),
        }
    )
    result["frequency"] = result["count"] / total
    result["cumulative_frequency"] = result["frequency"].cumsum()
    return result


def compute_correlation(
    df: pd.DataFrame, column1: str, column2: str, method: str = "pearson"
) -> CorrelationResult:
    """计算两个数值字段之间的相关系数（Pearson 或 Spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("不支持的相关系数方法。")
    if column1 == column2:
        raise ValueError("请选择两个不同的字段。")
    s1 = _numeric_column(df, column1).astype(float)
    s2 = _numeric_column(df, column2).astype(float)
    pair = pd.concat([s1.rename("x"), s2.rename("y")], axis=1).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对样本不足，至少需要 3 对。")
    coefficient = pair["x"].corr(pair["y"], method=method)
    if pd.isna(coefficient):
        raise ValueError("无法计算相关系数（可能某字段为常量）。")
    return CorrelationResult(method=method, coefficient=float(coefficient))
