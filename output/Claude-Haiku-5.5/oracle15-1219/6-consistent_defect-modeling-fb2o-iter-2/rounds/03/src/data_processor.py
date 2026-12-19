"""数据内容清洗模块：缺失值处理、异常值处理与 Z-score 标准化。"""

import numpy as np
import pandas as pd

try:
    from . import analysis
except ImportError:  # 作为顶层模块导入时（src 目录在 sys.path 中）
    import analysis

FILL_METHODS = ("mean", "median", "mode")
CUSTOM_PREFIX = "custom:"
OUTLIER_METHODS = ("iqr", "zscore")
OUTLIER_ACTIONS = ("mark", "replace")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _first_mode(series: pd.Series):
    """众数：出现次数最多的值；次数相同时取在数据中最先出现的值。"""
    non_null = series.dropna()
    if non_null.empty:
        return np.nan
    counts = non_null.value_counts()
    top = counts.max()
    tied = set(counts[counts == top].index)
    for value in non_null:
        if value in tied:
            return value
    return np.nan


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """对字段的缺失值进行填充。

    method 取值：
    - 'mean'（均值）、'median'（中位数）、'custom:<数值>'（自定义数值）：仅适用于数值型字段；
    - 'mode'（众数）：适用于任意类型字段（分类/文本/数值）。
    返回填充后的 DataFrame 副本。
    """
    _check_column(df, column)
    series = df[column]
    is_numeric = pd.api.types.is_numeric_dtype(series) and not pd.api.types.is_bool_dtype(series)

    if method == "mode":
        value = _first_mode(series)
    elif method in ("mean", "median") or (isinstance(method, str) and method.startswith(CUSTOM_PREFIX)):
        if not is_numeric:
            raise ValueError("缺失值填充（均值、中位数、自定义值）仅适用于数值型字段。")
        if method == "mean":
            value = series.mean()
        elif method == "median":
            value = series.median()
        else:
            raw = method[len(CUSTOM_PREFIX):]
            try:
                value = float(raw)
            except ValueError:
                raise ValueError("自定义填充值必须为有效数值。") from None
    else:
        raise ValueError("填充方式仅支持 mean、median、mode 或 custom:数值。")

    if pd.isna(value):
        raise ValueError("该字段没有有效数据，无法计算填充值。")
    result = df.copy()
    result[column] = series.fillna(value)
    return result


def delete_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """删除包含缺失值的记录（可指定判断的字段，默认所有字段）。"""
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_outliers(df: pd.DataFrame, column: str, method: str = "iqr",
                    action: str = "mark", threshold: float = 3.0) -> pd.DataFrame:
    """异常值处理。

    method: 'iqr' 或 'zscore'（zscore 时使用 threshold）。
    action: 'mark' 新增异常标记列；'replace' 将异常值替换为正常值的中位数。
    """
    _check_column(df, column)
    if method not in OUTLIER_METHODS:
        raise ValueError("异常值检测方法仅支持 iqr 或 zscore。")
    if action not in OUTLIER_ACTIONS:
        raise ValueError("异常值处理方式仅支持 mark 或 replace。")
    if method == "iqr":
        mask = analysis.outlier_mask_iqr(df, column)
    else:
        mask = analysis.outlier_mask_zscore(df, column, threshold)

    result = df.copy()
    if action == "mark":
        result[f"{column}_是否异常"] = mask.values
        return result
    if not mask.any():
        return result
    normal_values = result.loc[~mask, column]
    if normal_values.empty:
        raise ValueError("无法计算替换值：没有正常值。")
    replacement = float(normal_values.median())
    result[column] = result[column].astype(float)
    result.loc[mask, column] = replacement
    return result


def zscore_normalize(df: pd.DataFrame, column: str) -> pd.DataFrame:
    """Z-score 标准化：新增 '<字段>_zscore' 列。"""
    _check_column(df, column)
    z_values = analysis.zscore_series(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = z_values.values
    return result
