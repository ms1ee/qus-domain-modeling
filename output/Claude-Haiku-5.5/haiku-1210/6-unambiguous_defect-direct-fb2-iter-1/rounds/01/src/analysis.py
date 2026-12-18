"""统计分析模块：描述性统计、IQR异常值检测、频数分布与相关系数。"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段「{column}」不存在。")


def is_numeric_column(df: pd.DataFrame, column: str) -> bool:
    """判断字段是否为数值型（不含布尔型）。"""
    _check_column(df, column)
    series = df[column]
    return bool(ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series))


def get_numeric_columns(df: pd.DataFrame) -> List[str]:
    """返回所有数值型字段名。"""
    return [column for column in df.columns if is_numeric_column(df, column)]


def ensure_numeric(df: pd.DataFrame, column: str) -> pd.Series:
    """将字段转换为 float 序列；无法转换的非空内容会抛出 ValueError。"""
    _check_column(df, column)
    series = df[column]
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        return series.astype(float)
    converted = pd.to_numeric(series, errors="coerce")
    if bool((converted.isna() & series.notna()).any()):
        raise ValueError(f"字段「{column}」包含非数值内容，无法进行数值计算。")
    return converted.astype(float)


def iqr_bounds(series: Any) -> Tuple[float, float, float, float]:
    """计算 (Q1, Q3, 下界, 上界)，下界=Q1-1.5*IQR，上界=Q3+1.5*IQR。"""
    clean = pd.Series(series).dropna().astype(float)
    if clean.empty:
        nan = float("nan")
        return nan, nan, nan, nan
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - 1.5 * iqr, q3 + 1.5 * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """基于IQR算法识别数值字段中的异常值，返回异常值所在的行。"""
    values = ensure_numeric(df, column)
    _, _, lower, upper = iqr_bounds(values)
    if np.isnan(lower) or np.isnan(upper):
        return df.iloc[0:0].copy()
    mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    return df[mask].copy()


def _categorical_mode(non_null: pd.Series) -> Any:
    """计算众数：唯一众数返回单个值；存在并列时返回按首次出现顺序排列的列表。"""
    value_counts = non_null.value_counts()
    top_count = value_counts.max()
    tied = [value for value in value_counts[value_counts == top_count].index]
    # 按首次出现顺序排列并列众数
    first_seen = {}
    for position, value in enumerate(non_null.tolist()):
        if value not in first_seen:
            first_seen[value] = position
    tied.sort(key=lambda value: first_seen.get(value, 0))
    if len(tied) == 1:
        return tied[0]
    return tied


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """计算描述性统计。

    数值字段返回键：mean, median, std(样本标准差), range, quartiles({"25%","75%"})。
    分类字段返回键：counts, frequencies(比率), mode(唯一众数为单个值，并列时为列表), unique_count。
    """
    _check_column(df, column)
    if is_numeric_column(df, column):
        values = ensure_numeric(df, column).dropna()
        if values.empty:
            raise ValueError(f"字段「{column}」没有有效数值，无法计算统计量。")
        q25 = float(values.quantile(0.25))
        q75 = float(values.quantile(0.75))
        return {
            "mean": float(values.mean()),
            "median": float(values.median()),
            "std": float(values.std(ddof=1)) if len(values) > 1 else 0.0,
            "range": float(values.max() - values.min()),
            "quartiles": {"25%": q25, "75%": q75},
        }

    non_null = df[column].dropna()
    if non_null.empty:
        raise ValueError(f"字段「{column}」没有有效取值，无法计算统计量。")
    value_counts = non_null.value_counts()
    total = int(value_counts.sum())
    counts = {key: int(count) for key, count in value_counts.items()}
    frequencies = {key: count / total for key, count in counts.items()}
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": _categorical_mode(non_null),
        "unique_count": int(non_null.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str, bins: int = 10,
                           method: str = "width") -> pd.DataFrame:
    """生成数值字段频数分布表。method: width=等宽分箱，freq=等频分箱。"""
    if bins < 1:
        raise ValueError("分箱数量必须为正整数。")
    if method not in ("width", "freq"):
        raise ValueError("分箱方式仅支持 width（等宽）或 freq（等频）。")
    values = ensure_numeric(df, column).dropna()
    if values.empty:
        raise ValueError(f"字段「{column}」没有有效数值，无法生成频数分布。")
    if method == "width":
        categories = pd.cut(values, bins=bins, include_lowest=True)
    else:
        categories = pd.qcut(values, q=bins, duplicates="drop")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in zip(counts.index, counts.values):
        count = int(count)
        cumulative += count
        rows.append({
            "区间": str(interval),
            "下限": float(interval.left),
            "上限": float(interval.right),
            "频数": count,
            "频率": count / total if total else 0.0,
            "累计频数": cumulative,
            "累计频率": cumulative / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "下限", "上限", "频数", "频率", "累计频数", "累计频率"])


def correlation_matrix(df: pd.DataFrame, columns: Optional[Sequence[str]] = None,
                       method: str = "pearson") -> pd.DataFrame:
    """计算数值字段间的相关系数矩阵，method 可选 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    cols = list(columns) if columns else get_numeric_columns(df)
    if len(cols) < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    data = pd.DataFrame({column: ensure_numeric(df, column) for column in cols})
    return data.corr(method=method).round(4)
