"""数据内容清洗模块：缺失值统计与处理、异常值处理、Z-score标准化。"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, Union

import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_HANDLING_MODES = ("mark", "replace")
MARK_SUFFIX = "_异常标记"
ZSCORE_SUFFIX = "_zscore"


def _check_numeric_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")
    if not analysis.is_numeric_series(df[column]):
        raise ValueError(f"字段 '{column}' 不是数值字段，该操作仅适用于数值字段。")


def missing_record_statistics(df: pd.DataFrame) -> Dict[str, Union[int, float]]:
    """按记录维度统计缺失情况（不提供逐字段缺失统计）。"""
    total = len(df)
    missing_records = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "total_records": total,
        "records_with_missing": missing_records,
        "complete_records": total - missing_records,
        "missing_record_ratio": (missing_records / total) if total else 0.0,
    }


def drop_missing_rows(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    """删除含缺失值的记录；columns 为空时针对全部字段。"""
    if columns:
        for column in columns:
            if column not in df.columns:
                raise ValueError(f"字段 '{column}' 不存在。")
        return df.dropna(subset=columns).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """对数值字段的缺失值进行填充。method 取值为 mean / median / mode。"""
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}，可选 mean/median/mode。")
    _check_numeric_column(df, column)
    result = df.copy()
    series = result[column]
    if method == "mean":
        fill_value = series.mean()
    elif method == "median":
        fill_value = series.median()
    else:
        modes = series.mode()
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        fill_value = modes.iloc[0]
    if pd.isna(fill_value):
        raise ValueError("该字段全部为缺失值，无法计算填充值。")
    result[column] = series.fillna(fill_value)
    return result


def fill_missing_custom(df: pd.DataFrame, column: str, value: Union[float, str]) -> pd.DataFrame:
    """使用用户指定的数值填充数值字段的缺失值。"""
    _check_numeric_column(df, column)
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise ValueError("自定义填充值必须为数值。") from None
    result = df.copy()
    result[column] = result[column].fillna(number)
    return result


def handle_outliers(df: pd.DataFrame, column: str, method: str, handling_mode: str,
                    z_threshold: float = 3.0) -> Tuple[pd.DataFrame, int]:
    """异常值检测与处理。

    method: iqr（四分位距）或 zscore（Z-score，需要阈值）。
    handling_mode: mark 新增异常标记列；replace 将异常值替换为边界值。
    返回 (处理后的DataFrame, 异常值数量)。
    """
    _check_numeric_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法必须为 iqr 或 zscore。")
    if handling_mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式必须为 mark 或 replace。")
    if method == "zscore" and (z_threshold is None or z_threshold <= 0):
        raise ValueError("Z-score阈值必须为正数。")

    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce").astype(float)
    if values.dropna().empty:
        if handling_mode == "mark":
            result[column + MARK_SUFFIX] = False
        return result, 0

    if method == "iqr":
        lower, upper = analysis.iqr_bounds(values)
        mask = (values < lower) | (values > upper)
        clipped = values.clip(lower=lower, upper=upper)
    else:
        mean = values.mean()
        std = values.std(ddof=0)
        if pd.isna(std) or std == 0:
            mask = pd.Series(False, index=values.index)
            clipped = values
        else:
            z_scores = (values - mean) / std
            mask = z_scores.abs() > z_threshold
            clipped = values.clip(lower=mean - z_threshold * std, upper=mean + z_threshold * std)

    mask = mask.fillna(False).astype(bool)
    if handling_mode == "mark":
        result[column + MARK_SUFFIX] = mask.values
    else:
        result[column] = clipped
    return result, int(mask.sum())


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score标准化，结果保存到新列 <字段名>_zscore。"""
    _check_numeric_column(df, column)
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce").astype(float)
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        z_values = values * 0.0
    else:
        z_values = (values - mean) / std
    result[column + ZSCORE_SUFFIX] = z_values
    return result
