"""统计分析模块：异常值检测、Z-score 标准化、描述性统计、频数分布与相关系数。"""
from __future__ import annotations

import numpy as np
import pandas as pd

CATEGORICAL_DISTINCT_THRESHOLD = 10
IQR_MULTIPLIER = 1.5
OUTLIER_FLAG_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_zscore"
ZSCORE_FLAG_SUFFIX = "_zscore_异常"
CORRELATION_METHODS = ("pearson", "spearman")
BINNING_METHODS = ("equal_width", "equal_frequency")
OUTLIER_HANDLING_MODES = ("mark", "nan", "clip")


def _is_numeric(series: pd.Series) -> bool:
    return pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not _is_numeric(df[column]):
        raise ValueError(f"字段“{column}”不是数值型字段。")


def _to_python(value):
    return value.item() if isinstance(value, np.generic) else value


def iqr_bounds(df: pd.DataFrame, column: str) -> tuple:
    """计算 IQR 异常值的下界与上界（Q1 - 1.5*IQR，Q3 + 1.5*IQR）。"""
    _require_numeric(df, column)
    series = df[column].dropna()
    if series.empty:
        raise ValueError(f"字段“{column}”没有有效数值。")
    q1 = float(series.quantile(0.25))
    q3 = float(series.quantile(0.75))
    iqr = q3 - q1
    return q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr


def detect_outliers_iqr(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """使用 IQR 算法识别数值字段异常值，返回异常值所在的行。"""
    lower, upper = iqr_bounds(df, column)
    series = df[column]
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    return df.loc[mask].copy()


def handle_outliers(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """异常值处理：mark（新增标记列）、nan（替换为缺失值）、clip（截断至边界）。"""
    if mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效，可选：mark、nan、clip。")
    lower, upper = iqr_bounds(df, column)
    result = df.copy()
    mask = ((result[column] < lower) | (result[column] > upper)).fillna(False).astype(bool)
    if mode == "mark":
        result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = mask
    elif mode == "nan":
        result[column] = result[column].astype(float).where(~mask)
    else:
        result[column] = result[column].astype(float).clip(lower, upper)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> pd.DataFrame:
    """Z-score 标准化：新增标准化列，并按阈值标记 |z| 超过阈值的记录。"""
    _require_numeric(df, column)
    if threshold <= 0:
        raise ValueError("Z-score 阈值必须大于 0。")
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.isna(std) or std == 0:
        z = pd.Series(0.0, index=series.index).where(series.notna())
    else:
        z = (series - mean) / std
    result = df.copy()
    result[f"{column}{ZSCORE_SUFFIX}"] = z
    result[f"{column}{ZSCORE_FLAG_SUFFIX}"] = (z.abs() > threshold).fillna(False)
    return result


def get_descriptive_stats(df: pd.DataFrame, column: str) -> dict:
    """描述性统计。

    数值字段（唯一值数量 > 10）返回 mean、median、std、range、quartiles；
    其余字段返回 counts、frequencies、mode、unique_count。
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    series = df[column]

    if _is_numeric(series) and int(series.nunique(dropna=True)) > CATEGORICAL_DISTINCT_THRESHOLD:
        clean = series.dropna().astype(float)
        if clean.empty:
            raise ValueError(f"字段“{column}”没有有效数值。")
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

    non_null = series.dropna()
    counts_series = non_null.value_counts()
    total = int(counts_series.sum())
    counts = {_to_python(k): int(v) for k, v in counts_series.items()}
    frequencies = {
        _to_python(k): (float(v) / total if total else 0.0) for k, v in counts_series.items()
    }
    mode = _to_python(counts_series.index[0]) if len(counts_series) else None
    return {
        "counts": counts,
        "frequencies": frequencies,
        "mode": mode,
        "unique_count": int(len(counts_series)),
    }


def frequency_distribution(df: pd.DataFrame, column: str, method: str = "equal_width", bin_count: int = 10) -> pd.DataFrame:
    """数值字段频数分布表，支持等宽（equal_width）与等频（equal_frequency）分箱。"""
    _require_numeric(df, column)
    if method not in BINNING_METHODS:
        raise ValueError("分箱方式无效，可选：equal_width、equal_frequency。")
    if bin_count < 2:
        raise ValueError("分箱数不能小于 2。")
    series = df[column].dropna().astype(float)
    if series.empty:
        raise ValueError(f"字段“{column}”没有有效数值。")
    if method == "equal_width":
        categories = pd.cut(series, bins=bin_count)
    else:
        categories = pd.qcut(series, q=bin_count, duplicates="drop")
    counts = categories.value_counts().sort_index()
    rows = [
        {"下界": float(interval.left), "上界": float(interval.right), "频数": int(count)}
        for interval, count in counts.items()
    ]
    return pd.DataFrame(rows, columns=["下界", "上界", "频数"])


def correlation_matrix(df: pd.DataFrame, method: str = "pearson") -> pd.DataFrame:
    """计算数值字段之间的相关系数矩阵（pearson 或 spearman）。"""
    if method not in CORRELATION_METHODS:
        raise ValueError("相关系数方法无效，可选：pearson、spearman。")
    numeric = df.select_dtypes(include="number")
    numeric = numeric.loc[:, [c for c in numeric.columns if not pd.api.types.is_bool_dtype(numeric[c])]]
    if numeric.shape[1] < 2:
        raise ValueError("至少需要两个数值字段才能计算相关系数。")
    return numeric.corr(method=method)
