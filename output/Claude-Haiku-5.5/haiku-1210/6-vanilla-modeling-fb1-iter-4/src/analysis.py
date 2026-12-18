"""Descriptive statistics, distribution analysis, correlation and outlier handling."""
from __future__ import annotations

import numpy as np
import pandas as pd

from data_io import TYPE_NUMERIC, infer_data_type

DEFAULT_IQR_MULTIPLIER = 1.5
DEFAULT_ZSCORE_THRESHOLD = 3.0
FLAG_SUFFIX = "_是否异常"
ZSCORE_SUFFIX = "_zscore"
OUTLIER_HANDLING_MODES = ("mark", "nan", "median", "bounds")


def _check_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _numeric(df: pd.DataFrame, column) -> pd.Series:
    _check_column(df, column)
    series = pd.to_numeric(df[column], errors="coerce")
    if series.dropna().empty:
        raise ValueError(f"字段 '{column}' 不包含有效的数值数据。")
    return series


def iqr_bounds(series: pd.Series, multiplier: float = DEFAULT_IQR_MULTIPLIER) -> tuple[float, float]:
    if multiplier <= 0:
        raise ValueError("IQR倍数必须大于0。")
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("没有可用于计算的数值数据。")
    q1 = float(numeric.quantile(0.25))
    q3 = float(numeric.quantile(0.75))
    iqr = q3 - q1
    return q1 - multiplier * iqr, q3 + multiplier * iqr


def zscore_bounds(series: pd.Series, threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> tuple[float, float]:
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    numeric = pd.to_numeric(series, errors="coerce").dropna()
    if numeric.empty:
        raise ValueError("没有可用于计算的数值数据。")
    mean = float(numeric.mean())
    std = float(numeric.std()) if len(numeric) > 1 else 0.0
    if not np.isfinite(std):
        std = 0.0
    return mean - threshold * std, mean + threshold * std


def _bounds(series: pd.Series, method: str, threshold: float) -> tuple[float, float]:
    if method == "iqr":
        return iqr_bounds(series, threshold)
    if method == "zscore":
        return zscore_bounds(series, threshold)
    raise ValueError("不支持的异常检测方法，应为 iqr / zscore。")


def outlier_mask(df: pd.DataFrame, column, method: str, threshold: float) -> pd.Series:
    series = _numeric(df, column)
    low, high = _bounds(series, method, threshold)
    return ((series < low) | (series > high)).fillna(False).astype(bool)


def zscore_values(series: pd.Series) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.dropna().empty:
        raise ValueError("没有可用于计算的数值数据。")
    mean = numeric.mean()
    std = numeric.std()
    if pd.isna(std) or std == 0:
        return pd.Series(np.where(numeric.isna(), np.nan, 0.0), index=numeric.index)
    return (numeric - mean) / std


def zscore_normalize(df: pd.DataFrame, column) -> pd.DataFrame:
    """Add a Z-score normalised column named '<column>_zscore'."""
    _numeric(df, column)
    result = df.copy()
    result[f"{column}{ZSCORE_SUFFIX}"] = zscore_values(df[column])
    return result


def detect_outliers_iqr(df: pd.DataFrame, column) -> pd.DataFrame:
    """Return the rows whose value lies outside the 1.5 * IQR fences."""
    series = _numeric(df, column)
    low, high = iqr_bounds(series, DEFAULT_IQR_MULTIPLIER)
    mask = ((series < low) | (series > high)).fillna(False).astype(bool)
    return df[mask].copy()


def detect_outliers_zscore(df: pd.DataFrame, column, threshold: float = DEFAULT_ZSCORE_THRESHOLD) -> pd.DataFrame:
    """Return the rows whose absolute Z-score exceeds the threshold."""
    mask = outlier_mask(df, column, "zscore", threshold)
    return df[mask].copy()


def handle_outliers(df: pd.DataFrame, column, method: str, threshold: float, mode: str) -> pd.DataFrame:
    """Mark or replace outliers. mode: mark / nan / median / bounds."""
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效。")
    series = _numeric(df, column)
    low, high = _bounds(series, method, threshold)
    mask = ((series < low) | (series > high)).fillna(False).astype(bool)
    result = df.copy()
    if mode == "mark":
        result[f"{column}{FLAG_SUFFIX}"] = mask
    elif mode == "nan":
        result[column] = series.mask(mask)
    elif mode == "median":
        normal = series[~mask].dropna()
        if normal.empty:
            raise ValueError("除异常值外没有可用数据计算中位数。")
        result[column] = series.mask(mask, float(normal.median()))
    elif mode == "bounds":
        result[column] = series.clip(lower=low, upper=high)
    return result


def get_descriptive_stats(df: pd.DataFrame, column) -> dict:
    """Numerical: mean/median/std/range/quartiles. Categorical: counts/frequencies/mode/unique_count."""
    _check_column(df, column)
    if infer_data_type(df[column]) == TYPE_NUMERIC:
        values = pd.to_numeric(df[column], errors="coerce").dropna().astype(float)
        if values.empty:
            raise ValueError(f"字段 '{column}' 不包含有效的数值数据。")
        std = float(values.std()) if len(values) > 1 else 0.0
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
    values = df[column].dropna().astype(str)
    counts = values.value_counts()
    total = int(counts.sum())
    if total == 0:
        return {"counts": {}, "frequencies": {}, "mode": "", "unique_count": 0}
    return {
        "counts": {str(k): int(v) for k, v in counts.items()},
        "frequencies": {str(k): float(v) / total for k, v in counts.items()},
        "mode": str(counts.index[0]),
        "unique_count": int(counts.size),
    }


def frequency_distribution(df: pd.DataFrame, column, method: str = "equal_width", bins: int = 10) -> pd.DataFrame:
    """Frequency table with equal-width ('equal_width') or equal-frequency ('equal_frequency') bins."""
    series = _numeric(df, column).dropna()
    if bins < 1:
        raise ValueError("分箱数必须大于0。")
    if series.min() == series.max():
        raise ValueError("该字段取值完全相同，无法进行分箱。")
    if method == "equal_width":
        cats = pd.cut(series, bins=bins, include_lowest=True)
    elif method == "equal_frequency":
        cats = pd.qcut(series, q=bins, duplicates="drop")
    else:
        raise ValueError("分箱方法无效，应为 equal_width / equal_frequency。")
    counts = cats.value_counts(sort=False)
    total = int(counts.sum())
    intervals = list(counts.index)
    return pd.DataFrame({
        "区间下限": [float(iv.left) for iv in intervals],
        "区间上限": [float(iv.right) for iv in intervals],
        "频数": [int(v) for v in counts.values],
        "频率(%)": [round(int(v) / total * 100, 2) if total else 0.0 for v in counts.values],
    })


def correlation(df: pd.DataFrame, col_a, col_b, method: str = "pearson") -> float:
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，应为 pearson / spearman。")
    _check_column(df, col_a)
    _check_column(df, col_b)
    a = pd.to_numeric(df[col_a], errors="coerce")
    b = pd.to_numeric(df[col_b], errors="coerce")
    pair = pd.concat([a, b], axis=1).dropna()
    if len(pair) < 3:
        raise ValueError("有效样本不足（至少需要3条同时非空的记录）。")
    return float(pair.iloc[:, 0].corr(pair.iloc[:, 1], method=method))


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    if method not in ("pearson", "spearman"):
        raise ValueError("相关系数方法无效，应为 pearson / spearman。")
    numeric_cols = [c for c in df.columns if infer_data_type(df[c]) == TYPE_NUMERIC]
    if len(numeric_cols) < 2:
        raise ValueError("数值型字段不足两个，无法计算相关系数矩阵。")
    numeric = df[numeric_cols].apply(pd.to_numeric, errors="coerce")
    return numeric.corr(method=method)
