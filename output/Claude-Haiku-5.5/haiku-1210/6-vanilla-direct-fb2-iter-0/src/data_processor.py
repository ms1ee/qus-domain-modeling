"""数据内容清洗模块：缺失值统计/删除/填充，IQR 与 Z-score 异常值检测及处理，Z-score 标准化。"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src import analysis

OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "clip", "median", "delete")
FILL_METHODS = ("mean", "median", "mode")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if not analysis.is_numeric_column(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段。")


def missing_statistics(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """缺失值统计。返回 (字段维度统计表, 记录维度统计表)。"""
    total = len(df)
    miss_counts = df.isna().sum().values.astype(int)
    ratios = miss_counts / total if total else np.zeros(len(df.columns))
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": miss_counts,
        "缺失比例": ratios,
    })
    per_row = df.isna().sum(axis=1)
    with_missing = int((per_row > 0).sum())
    complete = int((per_row == 0).sum())
    record_df = pd.DataFrame({
        "指标": ["总记录数", "含缺失值记录数", "含缺失值记录比例", "完整记录数"],
        "数值": [
            total,
            with_missing,
            f"{(with_missing / total * 100 if total else 0):.2f}%",
            complete,
        ],
    })
    return field_df, record_df


def drop_missing(df: pd.DataFrame, columns: list | None = None) -> pd.DataFrame:
    """删除缺失值记录。columns 为空时检查全部字段。"""
    if columns:
        for col in columns:
            if col not in df.columns:
                raise KeyError(f"字段不存在：{col}")
        return df.dropna(subset=list(columns)).copy()
    return df.dropna().copy()


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """缺失值填充。method: "mean"（均值）、"median"（中位数）、"mode"（众数）、
    "custom:<值>"（自定义值，数值字段自动转换为数字）。返回填充后的 DataFrame。"""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    out = df.copy()
    series = out[column]
    method = str(method).strip()
    is_numeric = analysis.is_numeric_column(series)

    if method == "mean":
        if not is_numeric:
            raise ValueError("均值填充仅适用于数值字段。")
        value = series.mean()
    elif method == "median":
        if not is_numeric:
            raise ValueError("中位数填充仅适用于数值字段。")
        value = series.median()
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于众数填充的非空值。")
        value = modes.iloc[0]
    elif method.startswith("custom:"):
        raw = method[len("custom:"):]
        if raw == "":
            raise ValueError("自定义填充值不能为空。")
        if is_numeric:
            try:
                value = float(raw)
            except ValueError as exc:
                raise ValueError("数值字段的自定义填充值必须是数字。") from exc
        else:
            value = raw
    else:
        raise ValueError(f"不支持的填充方式：{method}")

    out[column] = series.fillna(value)
    return out


def outlier_bounds(series: pd.Series, method: str = "iqr", threshold: float = 3.0) -> tuple[float, float]:
    """计算异常值判定边界 (下界, 上界)。iqr 使用四分位距；zscore 使用均值 ± threshold × 标准差。"""
    values = series.dropna().astype(float)
    if method == "iqr":
        _, _, low, high = analysis.iqr_bounds(values)
        return low, high
    if method == "zscore":
        if threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0。")
        mean = float(values.mean()) if not values.empty else np.nan
        std = float(values.std()) if len(values) > 1 else np.nan
        return mean - threshold * std, mean + threshold * std
    raise ValueError("异常值检测方法无效，请选择 iqr 或 zscore。")


def outlier_mask(series: pd.Series, method: str = "iqr", threshold: float = 3.0) -> pd.Series:
    """返回异常值布尔掩码。"""
    low, high = outlier_bounds(series, method, threshold)
    values = series.astype(float)
    mask = (values < low) | (values > high)
    return mask.fillna(False).astype(bool)


def handle_outliers(
    df: pd.DataFrame,
    column: str,
    method: str = "iqr",
    action: str = "mark",
    threshold: float = 3.0,
) -> pd.DataFrame:
    """异常值处理。action: mark（新增标记列）、clip（截断为边界值）、median（替换为中位数）、delete（删除记录）。"""
    _require_numeric(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法无效。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式无效。")
    series = df[column].astype(float)
    low, high = outlier_bounds(series, method, threshold)
    mask = outlier_mask(series, method, threshold)
    out = df.copy()

    if action == "mark":
        out[f"{column}_异常标记"] = mask
    elif action == "clip":
        lower = float(low) if pd.notna(low) else None
        upper = float(high) if pd.notna(high) else None
        out[column] = series.clip(lower=lower, upper=upper)
    elif action == "median":
        median = float(series.median())
        out[column] = series.where(~mask, median)
    else:
        out = out.loc[~mask].copy()
    return out


def zscore_transform(df: pd.DataFrame, column: str, new_column: str | None = None) -> pd.DataFrame:
    """Z-score 标准化：新增标准化列 (x - 均值) / 标准差。"""
    _require_numeric(df, column)
    values = df[column].astype(float)
    mean = values.mean()
    std = values.std()
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为 0 或数据不足，无法进行 Z-score 标准化。")
    out = df.copy()
    name = new_column or f"{column}_zscore"
    out[name] = (values - mean) / std
    return out
