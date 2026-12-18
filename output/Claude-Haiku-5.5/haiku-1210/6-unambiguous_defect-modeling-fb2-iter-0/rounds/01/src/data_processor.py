"""Data content cleaning: missing value statistics/handling and outlier handling."""
from typing import Optional, Tuple

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

import analysis

FILL_METHODS = {
    "drop": "删除缺失值所在记录",
    "mean": "均值填充（仅数值型）",
    "median": "中位数填充（仅数值型）",
    "zero": "0填充（仅数值型）",
    "mode": "众数填充",
    "ffill": "向前填充",
    "bfill": "向后填充",
}

OUTLIER_METHODS = {"iqr": "IQR（四分位距）", "zscore": "Z-score"}

OUTLIER_ACTIONS = {
    "mark": "标记异常值（新增标记字段）",
    "clip": "截断至边界值（Winsorize）",
    "median": "替换为中位数",
    "nan": "替换为空值",
    "remove": "删除异常记录",
}

OUTLIER_FLAG_SUFFIX = "_异常标记"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def missing_value_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """返回 (字段维度缺失统计, 记录维度缺失统计)。"""
    total = len(df)
    field_rows = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        field_rows.append({
            "字段名": col,
            "缺失数量": missing,
            "缺失比例": round(missing / total, 4) if total else 0.0,
        })
    field_stats = pd.DataFrame(field_rows, columns=["字段名", "缺失数量", "缺失比例"])

    missing_per_row = df.isna().sum(axis=1)
    complete = int((missing_per_row == 0).sum())
    record_rows = [
        {"统计项": "记录总数", "数值": total},
        {"统计项": "完整记录数", "数值": complete},
        {"统计项": "含缺失值记录数", "数值": total - complete},
        {"统计项": "含缺失值记录比例", "数值": round((total - complete) / total, 4) if total else 0.0},
    ]
    for k, count in missing_per_row.value_counts().sort_index().items():
        record_rows.append({"统计项": f"缺失字段数为 {int(k)} 的记录数", "数值": int(count)})
    record_stats = pd.DataFrame(record_rows, columns=["统计项", "数值"])
    return field_stats, record_stats


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """对指定字段的缺失值执行删除或填充，返回处理后的DataFrame。
    method 取值：drop, mean, median, zero, mode, ffill, bfill。"""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的缺失值处理方法：{method}")

    series = df[column]
    if method == "drop":
        return df[series.notna()].reset_index(drop=True)

    result = df.copy()
    if method in ("ffill", "bfill"):
        result[column] = series.ffill() if method == "ffill" else series.bfill()
        return result

    if method in ("mean", "median", "zero"):
        if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
            raise ValueError("该填充方法仅适用于数值型字段。")
        if method == "mean":
            fill_value = series.mean()
        elif method == "median":
            fill_value = series.median()
        else:
            fill_value = 0
    else:  # mode
        modes = series.mode()
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        fill_value = modes.iloc[0]

    if pd.isna(fill_value):
        raise ValueError("该字段没有有效值，无法计算填充值。")
    result[column] = series.fillna(fill_value)
    return result


def fill_missing_with_constant(df: pd.DataFrame, column: str, value: str) -> pd.DataFrame:
    _check_column(df, column)
    series = df[column]
    result = df.copy()
    if ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series):
        try:
            fill_value = float(value)
        except ValueError:
            raise ValueError("数值型字段的填充值必须为数字。")
    else:
        fill_value = value
    result[column] = series.fillna(fill_value)
    return result


def drop_missing_records(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def handle_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                    threshold: Optional[float] = None, action: str = "mark") -> pd.DataFrame:
    """异常值检测与处理。
    method: iqr 或 zscore；threshold 为 IQR 系数（默认1.5）或 Z-score 阈值（默认3.0）；
    action: mark 标记、clip 截断、median 替换为中位数、nan 替换为空值、remove 删除记录。"""
    _check_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值检测方法：{method}")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    series = df[column]
    if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
        raise ValueError("异常值处理仅适用于数值型字段。")
    if threshold is not None and threshold <= 0:
        raise ValueError("阈值必须大于0。")

    values = series.astype(float)
    if method == "iqr":
        factor = analysis.IQR_FACTOR if threshold is None else threshold
        lower, upper, _, _ = analysis.iqr_bounds(values, factor)
    else:
        limit = analysis.DEFAULT_Z_THRESHOLD if threshold is None else threshold
        lower, upper = analysis.zscore_bounds(values, limit)

    outlier_mask = ((values < lower) | (values > upper)).fillna(False).astype(bool)
    result = df.copy()

    if action == "mark":
        result[f"{column}{OUTLIER_FLAG_SUFFIX}"] = outlier_mask
        return result
    if action == "remove":
        return df[~outlier_mask].reset_index(drop=True)
    if action == "clip":
        result[column] = values.clip(lower, upper)
        return result
    if action == "nan":
        result[column] = values.where(~outlier_mask, np.nan)
        return result
    # median
    result[column] = values.where(~outlier_mask, values.median())
    return result
