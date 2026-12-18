"""Data content cleaning: missing value handling, Z-score normalization and outlier treatment.

This module is importable both as ``src.data_processor`` and as a top-level ``data_processor`` module.
"""

import math
from typing import Optional, Sequence, Tuple

import numpy as np
import pandas as pd

try:
    from . import analysis
except ImportError:  # imported as a top-level module
    import analysis

FILL_METHODS = ("mean", "median", "mode")
OUTLIER_MODES = ("mark", "clip", "nan", "median")


def _require(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return df[column]


def missing_record_statistics(df: pd.DataFrame) -> Tuple[int, float]:
    """Return (number of records containing any missing value, proportion of such records)."""
    total = len(df)
    if total == 0 or len(df.columns) == 0:
        return 0, 0.0
    count = int(df.isna().any(axis=1).sum())
    return count, count / total


def delete_missing_records(df: pd.DataFrame, columns: Optional[Sequence[str]] = None) -> pd.DataFrame:
    """Delete records with missing values in the given columns (all columns when None)."""
    if columns:
        for column in columns:
            _require(df, column)
    result = df.dropna(subset=list(columns) if columns else None)
    return result.reset_index(drop=True)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """
    Fill missing values of a column.
    method: "mean" | "median" | "mode" | "custom:<number>"
    mean, median and custom values apply to numerical fields only.
    mode applies to any field: the most frequent value (ties resolved by first occurrence).
    Returns a filled copy of df.
    """
    series = _require(df, column)
    if not isinstance(method, str):
        raise ValueError("填充方式格式不正确。")
    values = analysis.coerce_numeric_series(series)
    result = df.copy()

    if method == "mode":
        source = values if values is not None else series
        valid = source.dropna().tolist()
        if not valid:
            raise ValueError("该字段没有有效数据，无法计算众数。")
        counts = {}
        for item in valid:
            counts[item] = counts.get(item, 0) + 1
        max_count = max(counts.values())
        fill_value = next(item for item in valid if counts[item] == max_count)
        result[column] = source.fillna(fill_value)
        return result

    if values is None:
        raise ValueError("缺失值填充仅适用于数值字段。")

    if method == "mean":
        fill_value = values.mean()
    elif method == "median":
        fill_value = values.median()
    elif method.startswith("custom:"):
        raw = method[len("custom:"):].strip()
        try:
            fill_value = float(raw)
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值。") from exc
        if not math.isfinite(fill_value):
            raise ValueError("自定义填充值必须为有限数值。")
    else:
        raise ValueError("不支持的填充方式，可选：mean、median、mode 或 custom:<数值>。")

    if pd.isna(fill_value):
        raise ValueError("该字段没有有效数值，无法计算填充值。")

    result[column] = values.fillna(float(fill_value))
    return result


def zscore_bounds(series: pd.Series, threshold: float) -> Tuple[float, float]:
    """Lower and upper value bounds corresponding to |z| = threshold."""
    values = analysis.coerce_numeric_series(series)
    if values is None:
        raise ValueError("Z-score 仅适用于数值字段。")
    clean = values.dropna()
    if len(clean) < 2:
        raise ValueError("Z-score 计算至少需要两个有效数值。")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    return mean - threshold * std, mean + threshold * std


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float) -> Tuple[pd.DataFrame, pd.Series]:
    """
    Add a Z-score normalized column '<column>_zscore' and return (result, outlier_mask)
    where outlier_mask marks records with |z| > threshold.
    """
    if threshold <= 0:
        raise ValueError("阈值必须大于0。")
    values = analysis.coerce_numeric_series(_require(df, column))
    if values is None:
        raise ValueError("Z-score 标准化仅适用于数值字段。")
    clean = values.dropna()
    if len(clean) < 2:
        raise ValueError("Z-score 标准化至少需要两个有效数值。")
    mean = float(clean.mean())
    std = float(clean.std(ddof=1))
    if std == 0 or pd.isna(std):
        z = pd.Series(0.0, index=values.index).where(values.notna())
    else:
        z = (values - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z.round(6)
    mask = (z.abs() > threshold).fillna(False).astype(bool)
    return result, mask


def handle_outliers(df: pd.DataFrame, column: str, mask: pd.Series, mode: str,
                    lower: Optional[float] = None, upper: Optional[float] = None) -> pd.DataFrame:
    """
    Handle outliers identified by `mask`.
    mode: "mark" (add '<column>_is_outlier' flag), "clip" (replace with bounds),
          "nan" (replace with missing), "median" (replace with median of non-outliers).
    """
    if mode not in OUTLIER_MODES:
        raise ValueError("不支持的异常值处理方式。")
    values = analysis.coerce_numeric_series(_require(df, column))
    if values is None:
        raise ValueError("异常值处理仅适用于数值字段。")
    mask_arr = np.asarray(mask, dtype=bool)
    if len(mask_arr) != len(df):
        raise ValueError("异常值标记与数据行数不一致。")

    result = df.copy()
    if mode == "mark":
        result[f"{column}_is_outlier"] = mask_arr
        return result

    result[column] = values
    if mode == "clip":
        if lower is None or upper is None:
            raise ValueError("截断处理需要提供上下边界。")
        result.loc[mask_arr, column] = values[mask_arr].clip(lower=lower, upper=upper)
    elif mode == "nan":
        result.loc[mask_arr, column] = np.nan
    else:
        normal_values = values[~mask_arr].dropna()
        if normal_values.empty:
            raise ValueError("没有非异常值，无法计算替换中位数。")
        result.loc[mask_arr, column] = float(normal_values.median())
    return result
