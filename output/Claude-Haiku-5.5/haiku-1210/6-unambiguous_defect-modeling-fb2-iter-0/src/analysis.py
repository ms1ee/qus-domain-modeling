"""Statistical analysis: outlier detection, z-score, descriptive statistics, distribution and correlation."""
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

IQR_FACTOR = 1.5
DEFAULT_Z_THRESHOLD = 3.0
DEFAULT_BINS = 10
DISTRIBUTION_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


def _numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    _require_column(df, column)
    series = df[column]
    if not _is_numeric(series):
        raise ValueError(f"字段“{column}”不是数值型字段，无法进行该分析。")
    return series.astype(float)


def iqr_bounds(series: pd.Series, factor: float = IQR_FACTOR) -> Tuple[float, float, float, float]:
    """返回 (下界, 上界, Q1, Q3)。"""
    if factor <= 0:
        raise ValueError("IQR系数必须大于0。")
    values = series.dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - factor * iqr, q3 + factor * iqr, q1, q3


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """返回使用 IQR 规则（1.5倍四分位距）判定的异常值所在记录。"""
    values = _numeric_values(df, column)
    lower, upper, _, _ = iqr_bounds(values)
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score 标准化（总体标准差 ddof=0）。"""
    values = series.astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(mean) or pd.isna(std):
        raise ValueError("字段没有有效数值。")
    if std == 0:
        return pd.Series(np.where(values.isna(), np.nan, 0.0), index=values.index)
    return (values - mean) / std


def zscore_bounds(series: pd.Series, threshold: float = DEFAULT_Z_THRESHOLD) -> Tuple[float, float]:
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    values = series.dropna().astype(float)
    if values.empty:
        raise ValueError("字段没有有效数值。")
    mean = float(values.mean())
    std = float(values.std(ddof=0))
    return mean - threshold * std, mean + threshold * std


def detect_outliers_zscore(df: pd.DataFrame, column: str,
                           threshold: float = DEFAULT_Z_THRESHOLD) -> pd.DataFrame:
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    values = _numeric_values(df, column)
    z = zscore_series(values)
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    return df.loc[mask].copy()


def normalize_zscore(df: pd.DataFrame, column: str, new_column: str = None) -> pd.DataFrame:
    """新增 Z-score 标准化字段，原字段保持不变。"""
    values = _numeric_values(df, column)
    result = df.copy()
    name = new_column or f"{column}_zscore"
    result[name] = zscore_series(values)
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """数值字段返回 mean/median/std/range/quartiles；
    分类字段返回 counts/frequencies/mode/unique_count。
    mode 为字符串：唯一众数直接返回该值；存在并列众数时按排序后以 ", " 连接。"""
    _require_column(df, column)
    series = df[column]
    if _is_numeric(series):
        values = series.dropna().astype(float)
        if values.empty:
            raise ValueError("字段没有有效数值，无法计算描述性统计。")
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

    values = series.dropna().astype(str)
    if values.empty:
        raise ValueError("字段没有有效值，无法计算描述性统计。")
    total = len(values)
    counts = values.value_counts()
    count_dict = {str(k): int(v) for k, v in counts.items()}
    frequency_dict = {str(k): float(v) / total for k, v in counts.items()}
    max_count = counts.max()
    modes = sorted(str(k) for k, v in counts.items() if v == max_count)
    return {
        "counts": count_dict,
        "frequencies": frequency_dict,
        "mode": ", ".join(modes),
        "unique_count": int(values.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width",
                           bins: int = DEFAULT_BINS) -> pd.DataFrame:
    """数值字段频数分布表（等宽或等频分箱）。"""
    if method not in DISTRIBUTION_METHODS:
        raise ValueError("分箱方法仅支持 equal_width（等宽）或 equal_frequency（等频）。")
    if bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("字段没有有效数值，无法生成频数分布。")
    if method == "equal_width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = len(values)
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": float(count) / total,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation(df: pd.DataFrame, column1: str, column2: str, method: str = "pearson") -> float:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    s1 = _numeric_values(df, column1)
    s2 = _numeric_values(df, column2)
    pair = pd.concat([s1.rename("a"), s2.rename("b")], axis=1).dropna()
    if len(pair) < 3:
        raise ValueError("有效成对样本不足（至少需要3对），无法计算相关系数。")
    coefficient = pair["a"].corr(pair["b"], method=method)
    if pd.isna(coefficient):
        raise ValueError("相关系数无法计算（字段可能为常数）。")
    return float(coefficient)


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    frames = {col: _numeric_values(df, col) for col in columns}
    return pd.DataFrame(frames).corr(method=method)
