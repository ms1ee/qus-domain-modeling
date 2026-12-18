"""数据内容清洗模块：缺失值统计与删除、异常值标记与处理、Z-score 标准化。"""

import numpy as np
import pandas as pd

from . import analysis

OUTLIER_METHODS = ("median", "clip", "null")


def missing_summary(df):
    """缺失值统计，返回 (字段维度统计表, 记录维度统计表)。"""
    total = len(df)
    missing = df.isna().sum()
    missing_values = [int(v) for v in missing.values]
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing_values,
        "缺失比例": [v / total if total else 0.0 for v in missing_values],
    }, columns=["字段名", "缺失数", "缺失比例"])
    row_missing = df.isna().sum(axis=1)
    counts = row_missing.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": [int(i) for i in counts.index],
        "记录数": [int(c) for c in counts.values],
    }, columns=["缺失字段数", "记录数"])
    record_df["占比"] = [c / total if total else 0.0 for c in record_df["记录数"]]
    return field_df, record_df


def delete_missing_rows(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为参与判断的字段，None 表示全部字段。"""
    if how not in ("any", "all"):
        raise ValueError("判断规则仅支持 any 或 all。")
    if columns is not None:
        missing = [c for c in columns if c not in df.columns]
        if missing:
            raise ValueError("字段不存在：" + "、".join(str(c) for c in missing))
    return df.dropna(subset=columns, how=how).reset_index(drop=True)


def drop_high_missing_columns(df, threshold):
    """删除缺失率超过阈值的字段，返回 (新 DataFrame, 被删除字段列表)。"""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失率阈值必须在 0 到 1 之间。")
    ratios = df.isna().mean()
    dropped = [c for c in df.columns if ratios[c] > threshold]
    return df.drop(columns=dropped), dropped


def mark_outliers(df, column, flag_column=None):
    """基于 IQR 规则新增异常标记列（布尔值），返回新 DataFrame。"""
    series = analysis.numeric_column(df, column)
    _, _, lower, upper = analysis.iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    result = df.copy()
    flag = flag_column or f"{column}_异常标记"
    result[flag] = mask.values
    return result


def replace_outliers(df, column, method="median"):
    """处理异常值：median(替换为非异常值中位数)、clip(截断至上下界)、null(替换为空值)。

    返回 (新 DataFrame, 处理的异常值数量)。
    """
    if method not in OUTLIER_METHODS:
        raise ValueError(f"不支持的异常值处理方式：{method}")
    series = analysis.numeric_column(df, column)
    _, _, lower, upper = analysis.iqr_bounds(series)
    mask = ((series < lower) | (series > upper)).fillna(False).astype(bool)
    count = int(mask.sum())
    if method == "clip":
        new_values = series.clip(lower, upper)
    elif method == "median":
        normal = series[~mask]
        fill_value = normal.median() if not normal.empty else series.median()
        new_values = series.mask(mask, fill_value)
    else:
        new_values = series.mask(mask, np.nan)
    result = df.copy()
    result[column] = new_values
    return result, count


def zscore_normalize(df, column, new_column=None):
    """Z-score 标准化，新增标准化列（默认 字段_zscore），返回新 DataFrame。"""
    series = analysis.numeric_column(df, column)
    mean = series.mean()
    std = series.std(ddof=0)
    if pd.notna(std) and std > 0:
        z_values = (series - mean) / std
    else:
        z_values = pd.Series(0.0, index=series.index)
    result = df.copy()
    result[new_column or f"{column}_zscore"] = z_values.values
    return result
