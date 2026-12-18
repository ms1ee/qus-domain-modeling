"""统计分析：描述统计、IQR/Z-score 异常值检测、频数分布与相关系数。"""
from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd

CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("width", "frequency")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _is_numeric_series(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _numeric_column(df: pd.DataFrame, column: str) -> pd.Series:
    _check_column(df, column)
    series = df[column]
    if not _is_numeric_series(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return series


def iqr_outlier_mask(series: pd.Series) -> pd.Series:
    """IQR 算法：超出 [Q1-1.5*IQR, Q3+1.5*IQR] 的值标记为异常。"""
    clean = series.dropna()
    if clean.empty:
        return pd.Series(False, index=series.index)
    q1 = float(clean.quantile(0.25))
    q3 = float(clean.quantile(0.75))
    iqr = q3 - q1
    lower = q1 - 1.5 * iqr
    upper = q3 + 1.5 * iqr
    return ((series < lower) | (series > upper)).astype(bool)


def zscore_series(series: pd.Series) -> pd.Series:
    """Z-score 标准化：(x - 均值) / 总体标准差。"""
    clean = series.dropna()
    if clean.empty:
        return pd.Series(float("nan"), index=series.index)
    mean = float(clean.mean())
    std = float(clean.std(ddof=0))
    if std == 0 or pd.isna(std):
        return pd.Series(0.0, index=series.index).where(series.notna())
    return (series - mean) / std


def zscore_outlier_mask(df: pd.DataFrame, column: str, threshold: float) -> pd.Series:
    """Z-score 异常值掩码：|z| > threshold 视为异常。"""
    series = _numeric_column(df, column)
    z_values = zscore_series(series)
    return (z_values.abs() > threshold).fillna(False).astype(bool)


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """返回通过 IQR 方法识别出的异常值所在行。"""
    series = _numeric_column(df, column)
    mask = iqr_outlier_mask(series)
    return df.loc[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """返回通过 Z-score 方法识别出的异常值所在行。"""
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    mask = zscore_outlier_mask(df, column, threshold)
    return df.loc[mask].copy()


def get_descriptive_stats(df: pd.DataFrame, column: str) -> Dict[str, Any]:
    """描述性统计。

    数值字段返回: mean, median, std, range, quartiles({"25%", "75%"})
    分类字段返回: counts, frequencies, mode, unique_count
    """
    _check_column(df, column)
    series = df[column]
    if _is_numeric_series(series):
        clean = series.dropna().astype(float)
        if clean.empty:
            nan = float("nan")
            return {"mean": nan, "median": nan, "std": nan, "range": nan,
                    "quartiles": {"25%": nan, "75%": nan}}
        return {
            "mean": float(clean.mean()),
            "median": float(clean.median()),
            "std": float(clean.std()) if len(clean) > 1 else 0.0,
            "range": float(clean.max() - clean.min()),
            "quartiles": {
                "25%": float(clean.quantile(0.25)),
                "75%": float(clean.quantile(0.75)),
            },
        }

    clean = series.dropna()
    total = len(clean)
    value_counts = clean.value_counts(sort=True)
    counts = {key: int(val) for key, val in value_counts.items()}
    frequencies = {key: (val / total if total else 0.0) for key, val in counts.items()}
    mode = str(value_counts.index[0]) if total else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(clean.nunique()),
    }


def frequency_distribution(df: pd.DataFrame, column: str,
                           method: str = "width", bins: int = 10) -> pd.DataFrame:
    """数值字段频数分布表。method: width=等宽分箱，frequency=等频分箱。"""
    series = _numeric_column(df, column).dropna()
    if series.empty:
        raise ValueError(f"字段 {column} 没有有效数值，无法生成频数分布。")
    if bins < 1:
        raise ValueError("分箱数必须为正整数。")
    if method == "width":
        categories = pd.cut(series, bins=bins)
    elif method == "frequency":
        categories = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方式无效，应为 width（等宽）或 frequency（等频）。")
    counts = categories.value_counts(sort=False)
    total = int(counts.sum())
    cumulative = counts.cumsum()
    return pd.DataFrame({
        "区间": [str(interval) for interval in counts.index],
        "频数": [int(v) for v in counts.values],
        "频率": [(v / total if total else 0.0) for v in counts.values],
        "累计频数": [int(v) for v in cumulative.values],
    })


def correlation_matrix(df: pd.DataFrame, columns: List[str],
                       method: str = "pearson") -> pd.DataFrame:
    """多个数值字段之间的相关系数矩阵。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    if len(columns) < 2:
        raise ValueError("计算相关系数至少需要 2 个数值字段。")
    data = {col: _numeric_column(df, col) for col in columns}
    return pd.DataFrame(data).corr(method=method)


def correlation_coefficient(df: pd.DataFrame, col_a: str, col_b: str,
                            method: str = "pearson") -> float:
    """两个数值字段之间的相关系数。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，应为 pearson 或 spearman。")
    pair = pd.DataFrame({col_a: _numeric_column(df, col_a),
                         col_b: _numeric_column(df, col_b)}).dropna()
    if len(pair) < 2:
        raise ValueError("有效配对样本不足，无法计算相关系数。")
    return float(pair[col_a].corr(pair[col_b], method=method))
