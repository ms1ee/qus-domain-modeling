"""统计分析模块。

提供字段类型识别、IQR异常值检测、描述性统计、频数分布以及相关系数计算。
"""

from __future__ import annotations

import warnings
from typing import Any, Dict, Tuple

import pandas as pd

CATEGORICAL_DISTINCT_LIMIT = 10
DATE_PARSE_RATIO = 0.8
IQR_MULTIPLIER = 1.5
BINNING_METHODS = ("equal_width", "equal_frequency")
CORRELATION_METHODS = ("pearson", "spearman")


def is_numeric_series(series: pd.Series) -> bool:
    """判断字段是否为数值字段（布尔字段不视为数值字段）。"""
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def is_datetime_series(series: pd.Series) -> bool:
    """判断字段是否为日期字段。"""
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    if is_numeric_series(series) or pd.api.types.is_bool_dtype(series):
        return False
    values = series.dropna()
    if values.empty:
        return False
    sample = values.astype(str).head(200)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(sample, errors="coerce")
    return bool(parsed.notna().mean() >= DATE_PARSE_RATIO)


def classify_data_type(series: pd.Series) -> str:
    """返回字段数据类型：数值 / 日期 / 文本。"""
    if is_numeric_series(series):
        return "数值"
    if is_datetime_series(series):
        return "日期"
    return "文本"


def is_categorical_field(series: pd.Series) -> bool:
    """数值字段且唯一值数量不超过阈值时视为分类字段；文本字段不视为分类字段。"""
    return is_numeric_series(series) and series.nunique(dropna=True) <= CATEGORICAL_DISTINCT_LIMIT


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _require_column(df, column)
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段。")


def iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """计算 IQR 异常值检测的下界与上界。"""
    values = pd.to_numeric(series, errors="coerce").dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效的数值数据。")
    q1 = float(values.quantile(0.25))
    q3 = float(values.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的记录。"""
    _require_numeric(df, column)
    if df[column].dropna().empty:
        return df.iloc[0:0].copy()
    lower, upper = iqr_bounds(df[column])
    mask = (df[column] < lower) | (df[column] > upper)
    return df[mask.fillna(False).astype(bool)].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """计算字段描述性统计。

    数值型字段（numeric dtype）返回 mean/median/std/range/quartiles；
    其他字段（文本等）返回 counts/frequencies/mode/unique_count。
    数值字段没有有效数据时，统计量返回 NaN。
    """
    _require_column(df, column)
    series = df[column]
    if is_numeric_series(series):
        values = series.dropna().astype(float)
        if values.empty:
            nan = float("nan")
            return {
                "mean": nan,
                "median": nan,
                "std": nan,
                "range": nan,
                "quartiles": {"25%": nan, "75%": nan},
            }
        q1 = float(values.quantile(0.25))
        q3 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q1, "75%": q3},
        }
    values = series.dropna().astype(str)
    counts = values.value_counts()
    total = int(counts.sum())
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): (int(v) / total if total else 0.0) for k, v in counts.items()},
        "mode": str(counts.index[0]) if not counts.empty else None,
        "unique_count": int(counts.size),
    }


def frequency_distribution(
    df: pd.DataFrame, column: str, method: str = "equal_width", bin_count: int = 10
) -> pd.DataFrame:
    """生成数值字段频数分布表（等宽或等频分箱）。"""
    _require_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方法必须为 equal_width（等宽）或 equal_frequency（等频）。")
    if bin_count < 2:
        raise ValueError("分箱数必须不小于2。")
    values = df[column].dropna().astype(float)
    if values.empty:
        raise ValueError("该字段没有有效数据。")
    if method == "equal_width":
        bins = pd.cut(values, bins=bin_count, include_lowest=True)
    else:
        bins = pd.qcut(values, q=bin_count, duplicates="drop")
    counts = bins.value_counts(sort=False)
    total = int(counts.sum())
    intervals = list(counts.index)
    count_values = [int(c) for c in counts.values]
    return pd.DataFrame(
        {
            "lower_bound": [float(iv.left) for iv in intervals],
            "upper_bound": [float(iv.right) for iv in intervals],
            "count": count_values,
            "frequency_rate": [round(c / total, 4) if total else 0.0 for c in count_values],
        }
    )


def _check_method(method: str) -> None:
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法必须为 pearson 或 spearman。")


def correlation_coefficient(
    df: pd.DataFrame, column1: str, column2: str, method: str = "pearson"
) -> float:
    """计算两个数值字段之间的相关系数。"""
    _check_method(method)
    _require_numeric(df, column1)
    _require_numeric(df, column2)
    if column1 == column2:
        raise ValueError("请选择两个不同的字段。")
    pair = df[[column1, column2]].dropna()
    if len(pair) < 2:
        raise ValueError("有效样本不足，无法计算相关系数。")
    value = pair[column1].astype(float).corr(pair[column2].astype(float), method=method)
    if pd.isna(value):
        raise ValueError("字段方差为0，无法计算相关系数。")
    return float(value)


def correlation_matrix(df: pd.DataFrame, columns: list, method: str = "pearson") -> pd.DataFrame:
    """计算多个数值字段之间的相关系数矩阵。"""
    _check_method(method)
    if len(columns) < 2:
        raise ValueError("至少需要选择两个数值字段。")
    for column in columns:
        _require_numeric(df, column)
    return df[columns].astype(float).corr(method=method)
