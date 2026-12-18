"""Data content cleaning: missing value handling and outlier handling."""

import math

import pandas as pd

try:
    from analysis import determine_data_type, iqr_bounds, to_numeric_series, TYPE_NUMERICAL
except ImportError:  # imported as part of the 'src' package
    from .analysis import determine_data_type, iqr_bounds, to_numeric_series, TYPE_NUMERICAL

FILL_METHODS_HINT = "mean、median、mode、custom:<数值>"


def _validate_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("输入数据必须为 DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def get_missing_record_summary(df):
    """Missing statistics by record dimension (not per field)."""
    total = len(df)
    missing_mask = df.isna().any(axis=1)
    missing_records = int(missing_mask.sum())
    return {
        "total_records": total,
        "records_with_missing": missing_records,
        "complete_records": total - missing_records,
        "missing_record_proportion": (missing_records / total) if total else 0.0,
    }


def delete_missing_records(df, columns=None):
    """Delete records containing missing values in the given columns
    (or in any column when columns is None)."""
    if columns is not None:
        for col in columns:
            _validate_column(df, col)
    return df.dropna(subset=columns).reset_index(drop=True)


def _parse_custom_number(text):
    try:
        value = float(text)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    return value


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a numerical field.

    method: 'mean', 'median', 'mode', 'custom:<number>', or a plain number string
    which is used as a custom fill value.
    Returns the filled DataFrame (a copy).
    """
    _validate_column(df, column)
    if determine_data_type(df[column]) != TYPE_NUMERICAL:
        raise ValueError(f"字段 '{column}' 不是数值型字段，不能进行缺失值填充。")
    numeric = to_numeric_series(df[column])
    text = str(method).strip()
    lowered = text.lower()

    if lowered == "mean":
        fill_value = numeric.mean()
    elif lowered == "median":
        fill_value = numeric.median()
    elif lowered == "mode":
        modes = numeric.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数。")
        fill_value = float(modes.iloc[0])
    elif lowered.startswith("custom:"):
        raw = text[len("custom:"):].strip()
        fill_value = _parse_custom_number(raw)
        if fill_value is None:
            raise ValueError(f"自定义填充值 '{raw}' 不是有效数值。")
    else:
        fill_value = _parse_custom_number(text)
        if fill_value is None:
            raise ValueError(f"不支持的填充方式，可选：{FILL_METHODS_HINT}。")

    if pd.isna(fill_value):
        raise ValueError("该字段没有可用于计算的非缺失值。")

    result = df.copy()
    result[column] = numeric.fillna(fill_value)
    return result


def handle_outliers(df, column, handling_mode):
    """Handle IQR outliers of a numerical field.

    handling_mode:
        'mark'    -> add boolean column '<column>_is_outlier'
        'replace' -> replace outlier values with the IQR boundary values
    """
    _validate_column(df, column)
    lower, upper = iqr_bounds(df[column])
    numeric = to_numeric_series(df[column])
    outlier_mask = (numeric < lower) | (numeric > upper)
    result = df.copy()
    if handling_mode == "mark":
        result[f"{column}_is_outlier"] = outlier_mask.astype(bool)
    elif handling_mode == "replace":
        result[column] = numeric.clip(lower=lower, upper=upper)
    else:
        raise ValueError("异常值处理方式仅支持 mark 或 replace。")
    return result


def zscore_normalize(df, column, threshold):
    """Z-score normalization of a numerical field.

    Adds '<column>_zscore' (converted values) and '<column>_zscore_outlier'
    (True where |z| > threshold).
    """
    _validate_column(df, column)
    if threshold is None or threshold <= 0:
        raise ValueError("Z-score 阈值必须为正数。")
    numeric = to_numeric_series(df[column])
    mean = numeric.mean()
    std = numeric.std(ddof=0)
    if pd.isna(std) or std == 0:
        raise ValueError("该字段标准差为 0，无法进行 Z-score 标准化。")
    z = (numeric - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z
    result[f"{column}_zscore_outlier"] = (z.abs() > threshold).astype(bool)
    return result
