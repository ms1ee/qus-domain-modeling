"""Data cleaning: missing value statistics, deletion, filling, outlier handling and Z-score normalization."""
from typing import Any, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from src.analysis import iqr_bounds, is_numerical_series

OUTLIER_HANDLINGS = ("mark", "clip", "nan")
FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "constant")


def _check_column(df: pd.DataFrame, column: Any) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (field-level statistics, record-level statistics) of missing values."""
    total_fields = max(df.shape[1], 1)
    field_stats = pd.DataFrame({
        "field": [str(c) for c in df.columns],
        "missing_count": df.isna().sum().values.astype(int),
        "missing_rate": df.isna().mean().values.round(4),
    })
    row_missing = df.isna().sum(axis=1)
    record_stats = pd.DataFrame({
        "record_index": df.index,
        "missing_count": row_missing.values.astype(int),
        "missing_rate": (row_missing / total_fields).values.round(4),
    })
    return field_stats, record_stats


def handle_missing_values_fill(df: pd.DataFrame, column: Any, method: str) -> pd.DataFrame:
    """Fill missing values of one column.

    method: "mean", "median", "mode", "ffill", "bfill", "zero" or "constant:<value>".
    Returns a new DataFrame with the filled column.
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    name, _, argument = str(method).partition(":")
    name = name.strip().lower()

    if name in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        value = numeric.mean() if name == "mean" else numeric.median()
        if pd.isna(value):
            raise ValueError("该字段没有可用于计算的数值")
        result[column] = series.fillna(float(value))
    elif name == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有非空取值，无法计算众数")
        result[column] = series.fillna(modes.iloc[0])
    elif name == "zero":
        result[column] = series.fillna(0)
    elif name == "ffill":
        result[column] = series.ffill()
    elif name == "bfill":
        result[column] = series.bfill()
    elif name == "constant":
        if argument == "":
            raise ValueError("固定值填充需要提供填充值")
        value = argument
        if is_numerical_series(series):
            try:
                value = float(argument)
            except ValueError:
                raise ValueError("数值字段的填充值必须是数字")
        result[column] = series.fillna(value)
    else:
        raise ValueError(f"不支持的填充方式: {method}")
    return result


def delete_missing_rows(df: pd.DataFrame, columns: Optional[Sequence[Any]] = None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns when None)."""
    if columns:
        for column in columns:
            _check_column(df, column)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def drop_missing_columns(df: pd.DataFrame, threshold: float = 1.0) -> pd.DataFrame:
    """Drop fields whose missing rate is strictly greater than threshold."""
    if not 0.0 <= threshold <= 1.0:
        raise ValueError("缺失率阈值必须在 0 到 1 之间")
    rates = df.isna().mean()
    to_drop = rates[rates > threshold].index.tolist()
    return df.drop(columns=to_drop)


def handle_outliers(df: pd.DataFrame, column: Any, handling: str = "mark") -> pd.DataFrame:
    """Handle IQR outliers of a numerical column.

    handling: "mark" (adds boolean column "<column>_is_outlier"),
              "clip" (replace with IQR bounds), "nan" (replace with missing values).
    """
    _check_column(df, column)
    if handling not in OUTLIER_HANDLINGS:
        raise ValueError(f"不支持的异常值处理方式: {handling}")
    lower, upper = iqr_bounds(df[column])
    numeric = pd.to_numeric(df[column], errors="coerce")
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    result = df.copy()
    if handling == "mark":
        result[f"{column}_is_outlier"] = mask.values
    elif handling == "clip":
        result[column] = numeric.clip(lower=lower, upper=upper)
    else:
        result[column] = numeric.where(~mask)
    return result


def zscore_normalize(df: pd.DataFrame, column: Any) -> pd.DataFrame:
    """Add a Z-score normalized column named "<column>_zscore" (sample standard deviation)."""
    _check_column(df, column)
    numeric = pd.to_numeric(df[column], errors="coerce")
    mean = numeric.mean()
    if pd.isna(mean):
        raise ValueError("该字段没有可用于标准化的数值")
    std = numeric.std()
    scale = float(std) if (not pd.isna(std) and std != 0) else 1.0
    result = df.copy()
    result[f"{column}_zscore"] = (numeric - mean) / scale
    return result
