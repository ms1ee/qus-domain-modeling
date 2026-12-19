"""数据内容清洗模块：缺失值统计/删除/填充，异常值处理与Z-score标准化。"""
import numpy as np
import pandas as pd

import analysis

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
OUTLIER_ACTIONS = ("mark", "clip", "null")
DELETE_MODES = ("any", "all")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def missing_summary(df):
    """返回 (字段级缺失统计 DataFrame, 记录级缺失统计 dict)。"""
    total = len(df)
    missing_counts = [int(df[c].isna().sum()) for c in df.columns]
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": missing_counts,
        "缺失比例": [m / total if total else 0.0 for m in missing_counts],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    record_summary = {
        "总记录数": total,
        "含缺失值记录数": rows_with_missing,
        "完整记录数": total - rows_with_missing,
        "记录缺失比例": rows_with_missing / total if total else 0.0,
    }
    return field_df, record_summary


def delete_missing(df, columns=None, how="any"):
    """删除含缺失值的记录。columns 为 None 时检查全部字段；how 为 any 或 all。"""
    if how not in DELETE_MODES:
        raise ValueError(f"不支持的删除模式：{how}")
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns if columns else None, how=how).reset_index(drop=True)


def handle_missing_values_fill(df, column, method):
    """使用指定方法填充字段的缺失值，返回填充后的 DataFrame（副本）。"""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")

    result = df.copy()
    series = result[column]

    if method in ("mean", "median", "zero") and not analysis.is_numeric_column(result, column):
        raise ValueError("均值、中位数与零值填充仅适用于数值型字段")

    if method == "ffill":
        filled = series.ffill()
    elif method == "bfill":
        filled = series.bfill()
    else:
        if method == "mean":
            value = series.mean()
        elif method == "median":
            value = series.median()
        elif method == "mode":
            modes = series.mode(dropna=True)
            if modes.empty:
                raise ValueError("该字段没有非空值，无法计算众数")
            value = modes.iloc[0]
        else:
            value = 0
        if pd.isna(value):
            raise ValueError("该字段全部为缺失值，无法计算填充值")
        filled = series.fillna(value)

    result[column] = filled
    return result


def handle_outliers(df, column, action):
    """
    异常值处理（基于 IQR 边界）。
    action: mark（新增标记列）、clip（截断为边界值）、null（替换为缺失值）。
    """
    _check_column(df, column)
    if not analysis.is_numeric_column(df, column):
        raise ValueError("异常值处理仅适用于数值型字段")
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")

    result = df.copy()
    mask = analysis.outlier_mask(result[column]).to_numpy()

    if action == "mark":
        name = f"{column}_是否异常"
        while name in result.columns:
            name += "_"
        result[name] = mask
    elif action == "clip":
        lower, upper = analysis.iqr_bounds(result[column])
        if not np.isnan(lower):
            values = pd.to_numeric(result[column], errors="coerce")
            result[column] = values.clip(lower=lower, upper=upper)
    else:
        result.loc[mask, column] = np.nan
    return result


def zscore_normalize(df, column):
    """Z-score 标准化（样本标准差 ddof=1），结果存入新字段 <字段>_zscore。"""
    _check_column(df, column)
    if not analysis.is_numeric_column(df, column):
        raise ValueError("Z-score 标准化仅适用于数值型字段")
    values = pd.to_numeric(df[column], errors="coerce")
    mean = values.mean()
    std = values.std(ddof=1)
    if pd.isna(std) or std == 0:
        raise ValueError("字段标准差为0或有效样本不足，无法进行Z-score标准化")
    result = df.copy()
    name = f"{column}_zscore"
    while name in result.columns:
        name += "_"
    result[name] = (values - mean) / std
    return result
</parser_error>
