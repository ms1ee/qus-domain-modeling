"""Data content cleaning: missing value statistics/handling, outlier handling and Z-score normalization."""
import numpy as np
import pandas as pd

from analysis import iqr_bounds
from utils import is_numeric_column, to_numeric_series

NUMERIC_FILL_METHODS = ("mean", "median")
MODE_FILL_METHOD = "mode"


def missing_statistics(df: pd.DataFrame):
    """Return (field_level_dataframe, record_level_summary_dict)."""
    total = len(df)
    missing_counts = df.isna().sum()
    field_df = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": [int(v) for v in missing_counts.values],
        "缺失率": [round(int(v) / total, 4) if total else 0.0 for v in missing_counts.values],
    })
    rows_with_missing = int(df.isna().any(axis=1).sum()) if total else 0
    summary = {
        "记录总数": total,
        "含缺失值记录数": rows_with_missing,
        "含缺失值记录占比": round(rows_with_missing / total, 4) if total else 0.0,
    }
    return field_df, summary


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a field.
    method: 'mean' / 'median' (numeric only), 'mode', or any other string used as a custom value."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    result = df.copy()
    series = result[column]
    if not series.isna().any():
        return result
    numeric = is_numeric_column(series)

    if method in NUMERIC_FILL_METHODS:
        if not numeric:
            label = "均值" if method == "mean" else "中位数"
            raise ValueError(f"字段 {column} 不是数值型，无法使用{label}填充。")
        values = to_numeric_series(series)
        fill_value = values.mean() if method == "mean" else values.median()
        result[column] = values.fillna(fill_value)
    elif method == MODE_FILL_METHOD:
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段没有可用于填充的众数。")
        result[column] = series.fillna(modes.iloc[0])
    else:
        if numeric:
            try:
                fill_value = float(method)
            except ValueError as exc:
                raise ValueError(f"字段 {column} 为数值型，自定义填充值必须是数字。") from exc
            result[column] = to_numeric_series(series).fillna(fill_value)
        else:
            result[column] = series.fillna(method)
    return result


def delete_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns if None)."""
    return df.dropna(subset=columns).reset_index(drop=True)


def handle_outliers(df: pd.DataFrame, column: str, action: str = "mark", replace_method: str = "clip") -> pd.DataFrame:
    """Handle IQR outliers.
    action: 'mark' adds a marker column; 'replace' applies replace_method:
      'clip' (cap at IQR bounds), 'missing' (set to NaN), 'median' (set to median of normal values)."""
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法进行异常值检测。")
    lower, upper = iqr_bounds(df, column)
    values = to_numeric_series(df[column])
    mask = ((values < lower) | (values > upper)).to_numpy(dtype=bool)
    result = df.copy()
    if action == "mark":
        result[f"{column}_异常标记"] = np.where(mask, "异常", "正常")
    elif action == "replace":
        if replace_method == "clip":
            result[column] = values.clip(lower, upper)
        elif replace_method == "missing":
            result[column] = values.mask(mask)
        elif replace_method == "median":
            median = values[~mask].median()
            result[column] = values.mask(mask, median)
        else:
            raise ValueError("不支持的异常值替换方式。")
    else:
        raise ValueError("不支持的异常值处理方式。")
    return result


def zscore_normalize(df: pd.DataFrame, column: str, threshold: float = 3.0) -> pd.DataFrame:
    """Z-score normalization: adds '<field>_Z分数' and a flag column '<field>_Z异常'
    marking values whose absolute Z-score exceeds the threshold."""
    if threshold <= 0:
        raise ValueError("Z-score阈值必须大于0。")
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值型，无法进行Z-score标准化。")
    values = to_numeric_series(df[column])
    mean = values.mean()
    std = values.std(ddof=0)
    if pd.isna(std) or std == 0:
        z_scores = values - mean
    else:
        z_scores = (values - mean) / std
    result = df.copy()
    result[f"{column}_Z分数"] = z_scores.round(4)
    result[f"{column}_Z异常"] = np.where(z_scores.abs() > threshold, "是", "否")
    return result
