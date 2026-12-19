"""数据内容清洗：缺失值统计、异常值标记/替换/删除、Z 分数标准化。"""
from __future__ import annotations

from typing import Tuple

import pandas as pd

from analysis import compute_iqr_bounds, zscore_series
from data_io import to_numeric_series
from validators import ValidationError

OUTLIER_HANDLING = {
    "mark": "标记异常值（新增标记列）",
    "clip": "替换为边界值",
    "nan": "替换为缺失值",
    "remove": "删除异常记录",
}
DEFAULT_Z_THRESHOLD = 3.0


def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """缺失值统计：返回（字段维度统计表，记录维度统计表）。"""
    total_rows = len(df)
    field_rows = []
    for column in df.columns:
        missing = int(df[column].isna().sum())
        field_rows.append({
            "字段": column,
            "缺失数": missing,
            "缺失率": (missing / total_rows) if total_rows else 0.0,
        })
    field_stats = pd.DataFrame(field_rows, columns=["字段", "缺失数", "缺失率"])

    record_missing = int((df.isna().sum(axis=1) > 0).sum()) if total_rows else 0
    record_rate = (record_missing / total_rows) if total_rows else 0.0
    record_stats = pd.DataFrame([
        {"统计维度": "含缺失值记录数", "数值": record_missing},
        {"统计维度": "含缺失值记录占比", "数值": record_rate},
        {"统计维度": "完整记录数", "数值": total_rows - record_missing},
    ])
    return field_stats, record_stats


def handle_outliers(
    df: pd.DataFrame,
    column: str,
    method: str,
    handling: str,
    z_threshold: float = DEFAULT_Z_THRESHOLD,
) -> Tuple[pd.DataFrame, int]:
    """异常值检测与处理。
    method：iqr（IQR 算法）或 zscore（Z 分数阈值）。
    handling：mark（标记）、clip（替换为边界值）、nan（替换为缺失值）、remove（删除记录）。
    返回 (处理后的 DataFrame, 异常值数量)。
    """
    if column not in df.columns:
        raise ValidationError(f"字段不存在：{column}")
    if handling not in OUTLIER_HANDLING:
        raise ValidationError("不支持的异常值处理方式")
    numeric = to_numeric_series(df[column])
    if numeric is None:
        raise ValidationError(f"字段“{column}”不是数值型字段")

    if method == "iqr":
        _, _, lower, upper = compute_iqr_bounds(numeric)
    elif method == "zscore":
        valid = numeric.dropna()
        if len(valid) < 2:
            raise ValidationError("样本量不足，无法计算Z分数")
        mean = float(valid.mean())
        std = float(valid.std(ddof=1))
        lower = mean - z_threshold * std
        upper = mean + z_threshold * std
    else:
        raise ValidationError("不支持的异常值检测方法")

    mask = (numeric < lower) | (numeric > upper)
    marked = int(mask.sum())
    result = df.copy()
    if handling == "mark":
        result[f"{column}_异常标记"] = mask
    elif handling == "clip":
        result[column] = numeric.clip(lower=lower, upper=upper)
    elif handling == "nan":
        result[column] = numeric.mask(mask)
    elif handling == "remove":
        result = result.loc[~mask].copy()
    return result, marked


def add_zscore_column(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z 分数标准化：新增 {字段}_zscore 列。"""
    if column not in df.columns:
        raise ValidationError(f"字段不存在：{column}")
    numeric = to_numeric_series(df[column])
    if numeric is None:
        raise ValidationError(f"字段“{column}”不是数值型字段")
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(numeric)
    return result
