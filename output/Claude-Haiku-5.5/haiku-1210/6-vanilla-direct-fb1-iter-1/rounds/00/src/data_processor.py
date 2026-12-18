"""数据内容清洗：缺失值统计、删除与填充，Z-score 标准化与异常值处理。"""

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from src.analysis import get_outlier_bounds, get_outlier_mask, require_column, require_numeric

FILL_METHODS = ("mean", "median", "mode")
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "nan", "cap")


def missing_statistics(df: pd.DataFrame) -> Dict[str, Any]:
    """按字段与记录两个维度统计缺失值。"""
    total = len(df)
    missing = [int(df[c].isna().sum()) for c in df.columns]
    field_stats = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数量": missing,
        "缺失比例": [m / total if total else 0.0 for m in missing],
    })
    per_row = df.isna().sum(axis=1)
    with_missing = int((per_row > 0).sum())
    summary = {
        "总记录数": total,
        "含缺失值记录数": with_missing,
        "完整记录数": total - with_missing,
        "含缺失值记录比例": with_missing / total if total else 0.0,
    }
    distribution = (per_row.value_counts().sort_index()
                    .rename_axis("缺失字段数").reset_index(name="记录数"))
    return {
        "field_stats": field_stats,
        "record_summary": summary,
        "record_distribution": distribution,
    }


def delete_missing(df: pd.DataFrame, columns: Optional[List[str]] = None,
                   how: str = "any") -> pd.DataFrame:
    """删除缺失值记录。how='any'：任一指定字段缺失即删除；how='all'：全部缺失才删除。"""
    if how not in ("any", "all"):
        raise ValueError("删除方式仅支持 any 或 all。")
    if columns:
        for col in columns:
            require_column(df, col)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def _parse_custom_value(text: str, series: pd.Series) -> Any:
    if pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series):
        try:
            return float(text)
        except ValueError as exc:
            raise ValueError("数值字段的自定义填充值必须为数字。") from exc
    if pd.api.types.is_datetime64_any_dtype(series):
        try:
            return pd.to_datetime(text)
        except (ValueError, TypeError) as exc:
            raise ValueError("日期字段的自定义填充值必须为有效日期。") from exc
    return text


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """使用均值、中位数、众数或自定义值填充指定字段的缺失值，返回填充后的 DataFrame 副本。"""
    require_column(df, column)
    if not isinstance(method, str) or method.strip() == "":
        raise ValueError("填充方式不能为空。")
    method_key = method.strip()
    result = df.copy()
    series = result[column]
    is_num = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)

    if method_key.lower() in FILL_METHODS:
        key = method_key.lower()
        if key == "mean":
            if not is_num:
                raise ValueError("均值填充仅适用于数值字段。")
            value = series.mean()
        elif key == "median":
            if not is_num:
                raise ValueError("中位数填充仅适用于数值字段。")
            value = series.median()
        else:
            modes = series.mode(dropna=True)
            value = modes.iloc[0] if not modes.empty else None
    else:
        value = _parse_custom_value(method_key, series)

    if value is None or pd.isna(value):
        raise ValueError("该字段没有有效的统计值，无法完成填充。")
    result[column] = series.fillna(value)
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化，新增列 '<字段>_zscore'。"""
    require_numeric(df, column)
    series = df[column].astype(float)
    mean = series.mean()
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或数据不足，无法进行 Z-score 标准化。")
    result = df.copy()
    result[f"{column}_zscore"] = (series - mean) / std
    return result


def handle_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                    action: str = "mark", threshold: Optional[float] = None) -> pd.DataFrame:
    """异常值处理。action: mark（新增标记列）/ nan（替换为缺失值）/ cap（截断至边界）。"""
    require_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式仅支持 mark、nan 或 cap。")
    series = df[column].astype(float)
    low, high = get_outlier_bounds(series, method, threshold)
    mask = get_outlier_mask(series, method, threshold)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif action == "nan":
        result[column] = series.mask(mask)
    else:
        result[column] = series.clip(lower=low, upper=high)
    return result
