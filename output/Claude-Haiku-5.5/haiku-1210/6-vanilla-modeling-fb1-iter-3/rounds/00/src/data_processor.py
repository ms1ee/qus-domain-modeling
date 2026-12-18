"""数据内容清洗：缺失值统计/删除/填充、异常值处理与 Z-score 标准化。"""
from __future__ import annotations

import pandas as pd

from src.analysis import zscore_series

MISSING_FILL_METHODS = ("mean", "median", "mode")
OUTLIER_HANDLING_MODES = ("mark", "replace")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def missing_statistics(df: pd.DataFrame) -> dict:
    """缺失值统计：按字段维度与记录维度。"""
    total_records = len(df)
    missing_count = df.isna().sum()
    by_field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in missing_count.values],
        "缺失率": [float(v) for v in (df.isna().mean().values if total_records else [0.0] * df.shape[1])],
    })
    per_record = df.isna().sum(axis=1)
    records_with_missing = int((per_record > 0).sum())
    distribution = per_record.value_counts().sort_index()
    by_record = {
        "total_records": total_records,
        "records_with_missing": records_with_missing,
        "missing_record_rate": (records_with_missing / total_records) if total_records else 0.0,
        "distribution": pd.DataFrame({
            "缺失字段数": [int(k) for k in distribution.index],
            "记录数": [int(v) for v in distribution.values],
        }),
    }
    return {"by_field": by_field, "by_record": by_record}


def delete_missing(df: pd.DataFrame, column: str = None) -> pd.DataFrame:
    """删除缺失记录：column 为 None 时删除任一字段缺失的记录，否则仅考虑该字段。"""
    if column is None:
        return df.dropna().reset_index(drop=True)
    _check_column(df, column)
    return df.dropna(subset=[column]).reset_index(drop=True)


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """填充指定字段的缺失值。

    method: "mean"（均值）、"median"（中位数）、"mode"（众数）或自定义值字符串。
    返回填充后的新 DataFrame（不修改原对象）。
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    if method is None or (isinstance(method, str) and method.strip() == ""):
        raise ValueError("填充方法不能为空。")

    key = method.strip().lower() if isinstance(method, str) else method
    if key == "mean":
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值填充仅适用于数值型字段。")
        value = series.mean()
    elif key == "median":
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("中位数填充仅适用于数值型字段。")
        value = series.median()
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        value = modes.iloc[0]
    else:
        if pd.api.types.is_numeric_dtype(series):
            try:
                value = float(method)
            except (TypeError, ValueError) as exc:
                raise ValueError("数值型字段的自定义填充值必须为数字。") from exc
        else:
            value = method

    if pd.isna(value):
        raise ValueError("无法计算填充值（字段可能全部为缺失）。")
    if series.isna().sum() == 0:
        return result
    result[column] = series.fillna(value)
    return result


def handle_outliers(df: pd.DataFrame, column: str, mask: pd.Series,
                    handling_mode: str) -> pd.DataFrame:
    """异常值处理。

    handling_mode: "mark" 新增标记列；"replace" 用非异常值的中位数替换异常值。
    """
    _check_column(df, column)
    if handling_mode not in OUTLIER_HANDLING_MODES:
        raise ValueError("异常值处理方式无效，应为 mark（标记）或 replace（替换）。")
    mask = mask.reindex(df.index).fillna(False).astype(bool)
    result = df.copy()
    if handling_mode == "mark":
        result[f"{column}_是否异常"] = mask
        return result
    normal_values = df[column][~mask].dropna()
    if normal_values.empty:
        raise ValueError("没有可用的正常值，无法计算替换值。")
    replacement = float(normal_values.median())
    result[column] = df[column].where(~mask, replacement)
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化，新增列 "<字段>_zscore"。"""
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    result = df.copy()
    result[f"{column}_zscore"] = zscore_series(df[column].astype(float))
    return result
