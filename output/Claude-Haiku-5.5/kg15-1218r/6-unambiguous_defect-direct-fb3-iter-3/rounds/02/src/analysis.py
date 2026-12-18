"""统计分析模块：描述性统计、异常值检测、频数分布与相关性分析。"""

from typing import Any, Dict, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

OUTLIER_METHODS = ("iqr", "zscore")
DEFAULT_IQR_FACTOR = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    return pd.to_numeric(df[column], errors="coerce")


def is_numeric_series(series: pd.Series) -> bool:
    """判断序列是否为数值型（排除布尔型）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _float_or_none(value: Any) -> Optional[float]:
    if value is None or pd.isna(value):
        return None
    return float(value)


def iqr_bounds(series: pd.Series, factor: float = DEFAULT_IQR_FACTOR) -> Tuple[float, float]:
    """计算 IQR 方法的下界与上界：[Q1 - k*IQR, Q3 + k*IQR]。"""
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return (float("nan"), float("nan"))
    q1 = values.quantile(0.25)
    q3 = values.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - factor * iqr), float(q3 + factor * iqr)


def zscore_series(series: pd.Series) -> pd.Series:
    """计算 Z-score 标准化结果：(x - 均值) / 样本标准差。"""
    values = pd.to_numeric(series, errors="coerce")
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(values.notna(), 0.0, np.nan), index=values.index)
    return (values - mean) / std


def outlier_bounds(
    series: pd.Series, method: str = "iqr", threshold: Optional[float] = None
) -> Tuple[float, float]:
    """根据检测方法计算异常值边界。"""
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    values = pd.to_numeric(series, errors="coerce").dropna()
    if method == "iqr":
        factor = DEFAULT_IQR_FACTOR if threshold is None else float(threshold)
        return iqr_bounds(values, factor)
    t = DEFAULT_ZSCORE_THRESHOLD if threshold is None else float(threshold)
    if values.empty:
        return (float("nan"), float("nan"))
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        return (float(mean), float(mean))
    return float(mean - t * std), float(mean + t * std)


def outlier_mask(
    df: pd.DataFrame, column: str, method: str = "iqr", threshold: Optional[float] = None
) -> pd.Series:
    """返回布尔序列，标记异常值所在行。"""
    values = _numeric_values(df, column)
    lower, upper = outlier_bounds(values, method, threshold)
    mask = (values < lower) | (values > upper)
    return mask.fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法检测数值字段异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column, "iqr")
    return df.loc[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z-score 方法检测数值字段异常值，返回异常值所在的行。"""
    mask = outlier_mask(df, column, "zscore", threshold)
    return df.loc[mask].copy()


def _numeric_stats(series: pd.Series) -> Dict[str, Any]:
    values = pd.to_numeric(series, errors="coerce").dropna()
    if values.empty:
        return {
            "mean": None,
            "median": None,
            "std": None,
            "range": None,
            "quartiles": {"25%": None, "75%": None},
        }
    quartiles = values.quantile([0.25, 0.75])
    return {
        "mean": _float_or_none(values.mean()),
        "median": _float_or_none(values.median()),
        "std": _float_or_none(values.std(ddof=1)),
        "range": _float_or_none(values.max() - values.min()),
        "quartiles": {
            "25%": _float_or_none(quartiles.loc[0.25]),
            "75%": _float_or_none(quartiles.loc[0.75]),
        },
    }


def _categorical_stats(series: pd.Series) -> Dict[str, Any]:
    """
    分类字段统计：
    counts: {取值: 频数}；frequencies: {取值: 频率(比例)}；
    mode: 唯一众数时为该取值本身，存在并列众数时为众数列表；
    unique_count: 不同取值的个数（不含缺失值）。
    """
    values = series.dropna()
    total = len(values)
    counts = values.value_counts(dropna=True)
    counts_dict = {k: int(v) for k, v in counts.items()}
    freq_dict = {k: (float(v) / total if total else 0.0) for k, v in counts.items()}
    modes = series.mode(dropna=True).tolist()
    if len(modes) == 1:
        mode_value: Any = modes[0]
    else:
        mode_value = modes
    unique_count = int(values.nunique(dropna=True))
    return {
        "counts": counts_dict,
        "frequencies": freq_dict,
        "mode": mode_value,
        "unique_count": unique_count,
    }


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """
    描述性统计。
    数值字段返回: mean, median, std(样本标准差), range, quartiles({"25%","75%"})
    分类字段返回: counts, frequencies(占比), mode(众数), unique_count
    """
    _check_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        return _numeric_stats(series)
    return _categorical_stats(series)


def frequency_distribution(
    df: pd.DataFrame, column: str, bins: int = 10, method: str = "width"
) -> pd.DataFrame:
    """生成数值字段频数分布表，支持等宽分箱(width)与等频分箱(frequency)。"""
    if bins < 1:
        raise ValueError("分箱数量必须大于 0。")
    values = _numeric_values(df, column).dropna()
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    elif method == "frequency":
        categories = pd.qcut(values, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式必须为 width(等宽) 或 frequency(等频)。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append(
            {
                "区间": str(interval),
                "频数": int(count),
                "频率": (float(count) / total) if total else 0.0,
                "累计频数": cumulative,
                "累计频率": (float(cumulative) / total) if total else 0.0,
            }
        )
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频数", "累计频率"])


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str], method: str = "pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵（Pearson 或 Spearman）。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要 2 个字段。")
    for col in columns:
        _check_column(df, col)
    numeric = pd.DataFrame({c: pd.to_numeric(df[c], errors="coerce") for c in columns})
    return numeric.corr(method=method)
