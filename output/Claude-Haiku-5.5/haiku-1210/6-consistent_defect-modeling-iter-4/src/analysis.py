"""统计分析：异常值检测、Z-score、描述性统计、频数分布与相关系数。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.utils import to_text

NUMERIC_CATEGORY_LIMIT = 10
CORRELATION_METHODS = ("pearson", "spearman")


def is_numeric_column(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """返回数值字段；字段不存在或非数值时抛出中文错误。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    if not is_numeric_column(series):
        raise ValueError(f"字段“{column}”不是数值字段。")
    return series


def iqr_bounds(values) -> tuple[float, float]:
    """计算 IQR 异常值下界与上界（Q1 - 1.5*IQR，Q3 + 1.5*IQR）。"""
    values = pd.Series(values).dropna().astype(float)
    if values.empty:
        return float("nan"), float("nan")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - 1.5 * iqr, q3 + 1.5 * iqr


def mark_outliers_iqr(df: pd.DataFrame, column: str) -> pd.Series:
    """返回与 df 索引对齐的布尔序列，True 表示 IQR 异常值。"""
    series = numeric_series(df, column).astype(float)
    low, high = iqr_bounds(series)
    mask = (series < low) | (series > high)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的记录。"""
    mask = mark_outliers_iqr(df, column)
    return df.loc[mask].copy()


def zscore_series(df: pd.DataFrame, column: str) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 标准差。标准差为 0 时结果全部为 0。"""
    series = numeric_series(df, column).astype(float)
    std = series.std()
    mean = series.mean()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(series.notna(), 0.0, np.nan), index=series.index)
    return (series - mean) / std


def zscore_bounds(series: pd.Series, threshold: float) -> tuple[float, float]:
    """Z-score 阈值对应的数值边界：均值 ± threshold * 标准差。"""
    values = pd.Series(series).dropna().astype(float)
    if values.empty:
        return float("nan"), float("nan")
    mean = float(values.mean())
    std = float(values.std())
    if pd.isna(std):
        return float("nan"), float("nan")
    return mean - threshold * std, mean + threshold * std


def mark_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    """Z-score 异常检测：|z| > threshold 视为异常。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    z = zscore_series(df, column)
    mask = z.abs() > threshold
    return mask.fillna(False).astype(bool)


def _opt(value):
    if value is None:
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return float(value)


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段（数值类型且唯一值个数 > 10）返回：
        mean, median, std, range, quartiles({"25%": ..., "75%": ...})
    其他字段（分类字段）返回：
        counts, frequencies, mode, unique_count
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    series = df[column]
    valid = series.dropna()

    if is_numeric_column(series) and valid.nunique() > NUMERIC_CATEGORY_LIMIT:
        values = valid.astype(float)
        q1 = values.quantile(0.25)
        q3 = values.quantile(0.75)
        return {
            "mean": _opt(values.mean()),
            "median": _opt(values.median()),
            "std": _opt(values.std()) if len(values) > 1 else None,
            "range": _opt(values.max() - values.min()),
            "quartiles": {"25%": _opt(q1), "75%": _opt(q3)},
        }

    total = int(len(valid))
    counts_series = valid.value_counts(dropna=True)
    counts = {to_text(k): int(v) for k, v in counts_series.items()}
    frequencies = {
        to_text(k): (int(v) / total if total else 0.0) for k, v in counts_series.items()
    }
    mode = next(iter(counts)) if counts else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(valid.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, binning: str = "equal_width",
                           bin_count: int = 5) -> pd.DataFrame:
    """数值字段频数分布表，binning 为 equal_width（等宽）或 equal_frequency（等频）。"""
    series = numeric_series(df, column).dropna().astype(float)
    if series.empty:
        raise ValueError("该字段没有可用于分箱的数值。")
    if bin_count < 2:
        raise ValueError("分箱个数不能小于 2。")
    if binning == "equal_width":
        categories = pd.cut(series, bins=bin_count, include_lowest=True)
    elif binning == "equal_frequency":
        categories = pd.qcut(series, q=bin_count, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，请选择等宽或等频分箱。")
    counts = categories.value_counts(sort=False)
    rows = [
        {"lower": float(interval.left), "upper": float(interval.right), "count": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["lower", "upper", "count"])


def _check_method(method: str) -> None:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，请选择 pearson 或 spearman。")


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """计算所有数值字段之间的相关系数矩阵。"""
    _check_method(method)
    cols = [c for c in df.columns if is_numeric_column(df[c])]
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return df[cols].astype(float).corr(method=method)


def correlation_between(df: pd.DataFrame, column_a: str, column_b: str, method: str = "pearson") -> float:
    """计算两个数值字段之间的相关系数（成对删除缺失值）。"""
    _check_method(method)
    a = numeric_series(df, column_a).astype(float)
    b = numeric_series(df, column_b).astype(float)
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 2:
        raise ValueError("有效成对记录不足两条，无法计算相关系数。")
    return float(pair["a"].corr(pair["b"], method=method))
