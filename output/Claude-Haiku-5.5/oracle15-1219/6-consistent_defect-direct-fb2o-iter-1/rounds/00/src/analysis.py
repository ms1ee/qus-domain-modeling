"""统计分析模块：数据类型识别、IQR 异常值检测、描述统计、频数分布与相关分析。"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any, Dict, List, Sequence, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

# 数值字段的不同取值数超过该阈值才视为数值型（否则视为分类型）
CATEGORY_THRESHOLD = 10

_DATE_PATTERN = re.compile(
    r"^\s*\d{4}[-/.]\d{1,2}[-/.]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?\s*$"
)


def to_python(value: Any) -> Any:
    """将 numpy 标量转换为 Python 原生类型。"""
    if isinstance(value, np.generic):
        return value.item()
    return value


def classify_field_type(series: pd.Series) -> str:
    """识别字段数据类型：返回 'numerical'（数值）、'date'（日期）或 'text'（文本）。"""
    if ptypes.is_bool_dtype(series):
        return "text"
    if ptypes.is_numeric_dtype(series):
        return "numerical"
    if ptypes.is_datetime64_any_dtype(series):
        return "date"
    non_null = series.dropna()
    if non_null.empty:
        return "text"
    sample = non_null.head(500)
    if all(isinstance(v, (_dt.date, _dt.datetime)) for v in sample):
        return "date"
    text_sample = sample.astype(str)
    if text_sample.map(lambda v: bool(_DATE_PATTERN.match(v))).mean() >= 0.9:
        return "date"
    try:
        pd.to_numeric(sample)
        return "numerical"
    except (ValueError, TypeError):
        return "text"


def analysis_kind(series: pd.Series) -> str:
    """返回统计类别：'numerical'（数值型）、'categorical'（分类型）、'text'（文本）或 'date'（日期）。"""
    ftype = classify_field_type(series)
    if ftype == "numerical":
        if series.nunique(dropna=True) > CATEGORY_THRESHOLD:
            return "numerical"
        return "categorical"
    return ftype


def get_numeric_columns(df: pd.DataFrame) -> List[str]:
    """返回统计类别为数值型的字段列表。"""
    return [c for c in df.columns if analysis_kind(df[c]) == "numerical"]


def numeric_series(df: pd.DataFrame, column: str) -> pd.Series:
    """获取数值字段（必要时强制转换为数值），非数值字段抛出 ValueError。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]
    if ptypes.is_bool_dtype(series):
        raise ValueError(f"字段“{column}”不是数值字段。")
    if ptypes.is_numeric_dtype(series):
        return series.astype(float)
    converted = pd.to_numeric(series, errors="coerce")
    original_valid = int(series.notna().sum())
    if original_valid == 0 or int(converted.notna().sum()) < original_valid:
        raise ValueError(f"字段“{column}”不是数值字段。")
    return converted.astype(float)


def get_iqr_bounds(series: pd.Series) -> Tuple[float, float]:
    """计算 IQR 异常值边界：下界 = Q1 - 1.5*IQR，上界 = Q3 + 1.5*IQR。"""
    q1 = series.quantile(0.25)
    q3 = series.quantile(0.75)
    iqr = q3 - q1
    return float(q1 - 1.5 * iqr), float(q3 + 1.5 * iqr)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    series = numeric_series(df, column)
    low, high = get_iqr_bounds(series)
    mask = ((series < low) | (series > high)).to_numpy()
    return df.loc[mask].copy()


def zscore_values(series: pd.Series) -> pd.Series:
    """Z-score 标准化（总体标准差）。标准差为 0 时返回全 0 序列。"""
    s = series.astype(float)
    mean = s.mean()
    std = s.std(ddof=0)
    if pd.isna(std) or std == 0:
        return s * 0.0
    return (s - mean) / std


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """计算字段描述统计。

    数值型返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类型返回: counts, frequencies, mode, unique_count
    文本/日期型返回: kind, unique_count, mode, missing_count
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    kind = analysis_kind(df[column])

    if kind == "numerical":
        s = numeric_series(df, column).dropna()
        if s.empty:
            raise ValueError(f"字段“{column}”没有有效数值。")
        return {
            "mean": float(s.mean()),
            "median": float(s.median()),
            "std": float(s.std(ddof=1)) if len(s) > 1 else 0.0,
            "range": float(s.max() - s.min()),
            "quartiles": {
                "25%": float(s.quantile(0.25)),
                "75%": float(s.quantile(0.75)),
            },
        }

    if kind == "categorical":
        s = df[column].dropna()
        counts = s.value_counts(sort=True)
        total = int(counts.sum())
        count_dict = {to_python(k): int(v) for k, v in counts.items()}
        freq_dict = {
            to_python(k): (float(v) / total if total else 0.0) for k, v in counts.items()
        }
        mode = to_python(counts.index[0]) if len(counts) else None
        return {
            "counts": count_dict,
            "frequencies": freq_dict,
            "mode": mode,
            "unique_count": int(len(counts)),
        }

    s = df[column].dropna()
    value_counts = s.astype(str).value_counts()
    mode = value_counts.index[0] if not value_counts.empty else None
    return {
        "kind": kind,
        "unique_count": int(s.nunique()),
        "mode": mode,
        "missing_count": int(df[column].isna().sum()),
    }


def frequency_distribution(
    df: pd.DataFrame, column: str, bins: int = 10, method: str = "width"
) -> pd.DataFrame:
    """生成数值字段频数分布表。method: 'width'（等宽）或 'frequency'（等频）。"""
    if method not in ("width", "frequency"):
        raise ValueError("分箱方式仅支持 width（等宽）或 frequency（等频）。")
    if not isinstance(bins, int) or bins < 1:
        raise ValueError("分箱数必须为大于 0 的整数。")
    series = numeric_series(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段“{column}”没有有效数值，无法生成频数分布。")
    try:
        if method == "width":
            categories = pd.cut(series, bins=bins, include_lowest=True)
        else:
            categories = pd.qcut(series, q=bins, duplicates="drop")
    except ValueError as exc:
        raise ValueError(f"分箱失败，请尝试减少分箱数：{exc}") from exc

    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    cumulative = 0
    for interval, count in counts.items():
        cumulative += int(count)
        rows.append({
            "区间": str(interval),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
            "累计频率": (cumulative / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间", "频数", "频率", "累计频率"])


def correlation_matrix(df: pd.DataFrame, columns: Sequence[str], method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 为 'pearson' 或 'spearman'。"""
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法仅支持 pearson 或 spearman。")
    cols = list(columns)
    if len(cols) < 2:
        raise ValueError("计算相关系数至少需要 2 个数值字段。")
    frame = pd.DataFrame({c: numeric_series(df, c).to_numpy() for c in cols})
    return frame.corr(method=method)
