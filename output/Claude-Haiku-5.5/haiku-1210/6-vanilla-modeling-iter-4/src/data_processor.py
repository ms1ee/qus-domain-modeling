"""Data content cleaning: missing values, outlier handling and Z-score normalization."""
from __future__ import annotations

from typing import List, Optional

import pandas as pd

from utils import is_numeric_series

FILL_KEYWORDS = ("mean", "median", "mode")
OUTLIER_ACTIONS = ("mark", "replace", "remove")


def missing_statistics_by_field(df: pd.DataFrame) -> pd.DataFrame:
    total = len(df)
    rows = []
    for col in df.columns:
        count = int(df[col].isna().sum())
        rows.append({
            "字段名": str(col),
            "缺失数量": count,
            "缺失比例": count / total if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段名", "缺失数量", "缺失比例"])


def missing_statistics_by_record(df: pd.DataFrame) -> dict:
    total = len(df)
    with_missing = int(df.isna().any(axis=1).sum())
    return {
        "total_records": total,
        "records_with_missing": with_missing,
        "missing_ratio": with_missing / total if total else 0.0,
    }


def delete_missing_rows(df: pd.DataFrame, columns: Optional[List] = None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        return df.dropna(subset=columns).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of `column`.

    method: 'mean' | 'median' | 'mode' | 'drop' (delete rows missing in column)
            or any other text, used as a custom fill value.
    Returns a new DataFrame.
    """
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    result = df.copy()
    series = result[column]
    keyword = str(method).strip().lower()

    if keyword == "drop":
        return result.dropna(subset=[column]).reset_index(drop=True)

    if keyword in FILL_KEYWORDS:
        if keyword in ("mean", "median"):
            if not is_numeric_series(series):
                raise ValueError("均值/中位数填充仅适用于数值型字段。")
            fill_value = series.mean() if keyword == "mean" else series.median()
            if pd.isna(fill_value):
                raise ValueError("该字段没有有效数值，无法计算填充值。")
        else:
            modes = series.mode(dropna=True)
            if modes.empty:
                raise ValueError("该字段没有有效值，无法计算众数。")
            fill_value = modes.iloc[0]
    else:
        if is_numeric_series(series):
            try:
                fill_value = float(str(method).strip())
            except ValueError as exc:
                raise ValueError("数值型字段的自定义填充值必须为数字。") from exc
        else:
            fill_value = str(method)

    result[column] = series.fillna(fill_value)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: Optional[str] = None) -> pd.DataFrame:
    """Add a column with Z-score normalized values of `column`."""
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    series = df[column]
    if not is_numeric_series(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    mean = series.mean()
    std = series.std()
    if pd.isna(mean):
        raise ValueError("该字段没有有效数值，无法标准化。")
    result = df.copy()
    target = new_column or f"{column}_zscore"
    if pd.isna(std) or std == 0:
        result[target] = 0.0
    else:
        result[target] = (series - mean) / std
    return result


def handle_outliers(df: pd.DataFrame, column: str, action: str,
                    lower: float, upper: float) -> pd.DataFrame:
    """Handle outliers outside [lower, upper].

    action: 'mark'    -> add boolean column '<column>_is_outlier'
            'replace' -> clip values to the bounds
            'remove'  -> delete outlier records
    """
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    if column not in df.columns:
        raise ValueError(f"字段不存在: {column}")
    series = df[column]
    if not is_numeric_series(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_is_outlier"] = mask
    elif action == "replace":
        result[column] = series.clip(lower=lower, upper=upper)
    else:
        result = result[~mask].reset_index(drop=True)
    return result
