"""统计分析：描述性统计、IQR/Z-score 异常检测、频数分布与相关系数。"""
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from data_loader import CATEGORICAL_MAX_DISTINCT, is_numeric_field, to_numeric_series

IQR_MULTIPLIER = 1.5
FREQUENCY_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def is_numerical_for_stats(df: pd.DataFrame, column: str) -> bool:
    """数值字段且取值个数超过分类阈值时按数值字段统计，否则按分类字段统计。"""
    check_column(df, column)
    series = df[column]
    if not is_numeric_field(series):
        return False
    return int(to_numeric_series(series).dropna().nunique()) > CATEGORICAL_MAX_DISTINCT


def compute_iqr_bounds(df: pd.DataFrame, column: str) -> Tuple[float, float, float, float]:
    """返回 (Q1, Q3, 下界, 上界)，上下界按 1.5 倍 IQR 计算。"""
    check_column(df, column)
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法计算 IQR。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def iqr_outlier_mask(df: pd.DataFrame, column: str) -> pd.Series:
    """IQR 算法异常值布尔掩码。"""
    _, _, lower, upper = compute_iqr_bounds(df, column)
    values = to_numeric_series(df[column])
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """返回 df 中该数值字段为 IQR 异常值的记录。"""
    mask = iqr_outlier_mask(df, column)
    return df.loc[mask].copy()


def zscore_values(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 总体标准差。"""
    check_column(df, column)
    values = to_numeric_series(df[column])
    std = values.std(ddof=0)
    mean = values.mean()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=df.index)
    return (values - mean) / std


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    """Z-score 绝对值超过阈值的异常值掩码。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_values(df, column)
    return (z.abs() > threshold).fillna(False).astype(bool)


def _numerical_stats(values: pd.Series) -> Dict[str, Any]:
    if values.empty:
        return {
            "mean": float("nan"),
            "median": float("nan"),
            "std": float("nan"),
            "range": float("nan"),
            "quartiles": {"25%": float("nan"), "75%": float("nan")},
        }
    q = values.quantile([0.25, 0.75])
    return {
        "mean": float(values.mean()),
        "median": float(values.median()),
        "std": float(values.std()) if len(values) > 1 else 0.0,
        "range": float(values.max() - values.min()),
        "quartiles": {"25%": float(q.loc[0.25]), "75%": float(q.loc[0.75])},
    }


def _categorical_stats(series: pd.Series) -> Dict[str, Any]:
    non_null = series.dropna()
    counts = non_null.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): (int(v) / total if total else 0.0) for k, v in counts.items()},
        "mode": str(counts.index[0]) if len(counts) else None,
        "unique_count": int(len(counts)),
    }


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段返回 mean/median/std/range/quartiles；取值个数未超过分类阈值的数值字段
    同时附带 counts/frequencies/mode/unique_count。非数值字段（文本等）返回
    counts/frequencies/mode/unique_count。
    """
    check_column(df, column)
    series = df[column]
    if is_numeric_field(series):
        values = to_numeric_series(series).dropna()
        result = _numerical_stats(values)
        if not is_numerical_for_stats(df, column):
            result.update(_categorical_stats(series))
        return result
    return _categorical_stats(series)


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表（等宽或等频分箱）。"""
    check_column(df, column)
    if method not in FREQUENCY_METHODS:
        raise ValueError("分箱方式必须为 equal_width 或 equal_frequency。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为正整数。")
    values = to_numeric_series(df[column]).dropna()
    if values.empty:
        raise ValueError(f"字段 {column} 没有有效数值。")
    if method == "equal_width":
        binned = pd.cut(values, bins=bins, include_lowest=True)
    else:
        binned = pd.qcut(values, q=bins, duplicates="drop")
    counts = binned.value_counts(sort=False)
    rows = [{"区间下限": float(interval.left), "区间上限": float(interval.right), "频数": int(count)}
            for interval, count in counts.items()]
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数"])


def correlation_coefficient(df: pd.DataFrame, col_a: str, col_b: str, method: str = "pearson") -> float:
    """两个数值字段之间的相关系数（pearson / spearman）。"""
    check_column(df, col_a)
    check_column(df, col_b)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    pair = pd.DataFrame({"a": to_numeric_series(df[col_a]),
                         "b": to_numeric_series(df[col_b])}).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本少于 3 条，无法计算相关系数。")
    return float(pair["a"].corr(pair["b"], method=method))


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """多个数值字段之间的相关系数矩阵。"""
    cols = list(columns)
    if len(cols) < 2:
        raise ValueError("计算相关系数至少需要两个字段。")
    for col in cols:
        check_column(df, col)
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    data = pd.DataFrame({c: to_numeric_series(df[c]) for c in cols})
    return data.corr(method=method)
