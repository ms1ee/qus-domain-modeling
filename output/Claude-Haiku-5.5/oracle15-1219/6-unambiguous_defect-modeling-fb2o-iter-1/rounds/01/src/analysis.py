"""统计分析模块：异常值检测（IQR）、Z 分数、描述性统计、频数分布与相关系数。"""
from __future__ import annotations

from typing import Tuple

import pandas as pd

from data_io import to_numeric_series
from validators import ValidationError

IQR_MULTIPLIER = 1.5


def _numeric_or_raise(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValidationError(f"字段不存在：{column}")
    numeric = to_numeric_series(df[column])
    if numeric is None:
        raise ValidationError(f"字段“{column}”不是数值型字段")
    return numeric


def compute_iqr_bounds(series: pd.Series) -> Tuple[float, float, float, float]:
    """计算 IQR 边界：返回 (Q1, Q3, 下界, 上界)，下界/上界 = Q1/Q3 ∓ 1.5 × IQR。"""
    valid = series.dropna()
    if valid.empty:
        raise ValidationError("该字段没有有效数值")
    q1 = float(valid.quantile(0.25))
    q3 = float(valid.quantile(0.75))
    iqr = q3 - q1
    return q1, q3, q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的记录（行）。"""
    numeric = _numeric_or_raise(df, column)
    _, _, lower, upper = compute_iqr_bounds(numeric)
    mask = (numeric < lower) | (numeric > upper)
    return df.loc[mask].copy()


def zscore_series(series: pd.Series) -> pd.Series:
    """Z 分数标准化：(x - 均值) / 样本标准差。标准差为 0 时返回全 0。"""
    valid = series.dropna()
    if len(valid) < 2:
        raise ValidationError("样本量不足（至少需要 2 个有效值）")
    mean = float(valid.mean())
    std = float(valid.std(ddof=1))
    if std == 0 or pd.isna(std):
        return series * 0.0
    return (series - mean) / std


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """使用 Z 分数阈值识别异常值（|Z| > threshold）。"""
    numeric = _numeric_or_raise(df, column)
    z = zscore_series(numeric)
    return df.loc[z.abs() > threshold].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。
    数值字段返回：mean、median、std（样本标准差）、range（极差）、quartiles（{"25%", "75%"}）。
    分类字段返回：counts（取值->频数）、frequencies（取值->频率，比例）、
    mode（众数：唯一众数为该取值字符串；多个并列众数时以 ", " 连接）、unique_count（唯一值数量）。
    """
    if column not in df.columns:
        raise ValidationError(f"字段不存在：{column}")
    series = df[column]
    numeric = to_numeric_series(series)
    if numeric is not None:
        valid = numeric.dropna()
        if valid.empty:
            raise ValidationError("该字段没有有效数值")
        std = float(valid.std(ddof=1)) if len(valid) > 1 else 0.0
        return {
            "mean": float(valid.mean()),
            "median": float(valid.median()),
            "std": std,
            "range": float(valid.max() - valid.min()),
            "quartiles": {
                "25%": float(valid.quantile(0.25)),
                "75%": float(valid.quantile(0.75)),
            },
        }

    valid = series.dropna()
    if valid.empty:
        raise ValidationError("该字段没有有效取值")
    value_counts = valid.map(str).value_counts()
    total = int(value_counts.sum())
    counts = {str(k): int(v) for k, v in value_counts.items()}
    frequencies = {k: v / total for k, v in counts.items()}
    max_count = max(counts.values())
    modes = [k for k, v in counts.items() if v == max_count]
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": ", ".join(modes),
        "unique_count": len(counts),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表。method：equal_width（等宽分箱）或 equal_frequency（等频分箱）。"""
    numeric = _numeric_or_raise(df, column).dropna()
    if numeric.empty:
        raise ValidationError("该字段没有有效数值")
    if bins < 1:
        raise ValidationError("分箱数量必须大于 0")
    if method == "equal_width":
        categories = pd.cut(numeric, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        categories = pd.qcut(numeric, q=bins, duplicates="drop")
    else:
        raise ValidationError("不支持的分箱方法")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    rows = []
    for interval, count in counts.items():
        rows.append({
            "区间下限": float(interval.left),
            "区间上限": float(interval.right),
            "频数": int(count),
            "频率": (int(count) / total) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["区间下限", "区间上限", "频数", "频率"])


def correlation_matrix(df: pd.DataFrame, columns, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵，method 可为 pearson 或 spearman。"""
    if method not in ("pearson", "spearman"):
        raise ValidationError("相关系数方法仅支持 pearson 或 spearman")
    columns = list(columns)
    if len(columns) < 2:
        raise ValidationError("至少需要选择两个数值字段")
    frame = pd.DataFrame({c: _numeric_or_raise(df, c) for c in columns})
    return frame.corr(method=method)
