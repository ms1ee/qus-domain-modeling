"""数据内容清洗模块：缺失值处理、异常值处理与 Z-score 标准化。"""

import pandas as pd

try:
    from .analysis import iqr_bounds
    from .data_loader import NUMERICAL, infer_column_type, to_numeric_series
except ImportError:  # 作为顶层模块导入时（src 位于 sys.path 中）
    from analysis import iqr_bounds
    from data_loader import NUMERICAL, infer_column_type, to_numeric_series


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _require_numerical(df, column):
    _check_column(df, column)
    if infer_column_type(df[column]) != NUMERICAL:
        raise ValueError(f"字段 {column} 不是数值字段，该操作仅适用于数值字段")
    return to_numeric_series(df[column])


def _first_mode(values):
    """返回众数；若存在并列，返回在数据中最先出现的并列值。"""
    counts = values.value_counts()
    top = counts[counts == counts.max()].index
    return values[values.isin(top)].iloc[0]


def missing_statistics(df):
    """按记录维度统计缺失情况（不提供逐字段缺失统计）。"""
    total = len(df)
    has_missing = df.isna().any(axis=1)
    missing_records = int(has_missing.sum())
    return {
        "total_records": total,
        "records_with_missing": missing_records,
        "missing_record_ratio": round(missing_records / total, 4) if total else 0.0,
        "complete_records": total - missing_records,
    }


def delete_missing_records(df, columns=None):
    """删除含缺失值的记录；columns 为空时判断全部字段。"""
    if columns:
        for column in columns:
            _check_column(df, column)
        return df.dropna(subset=list(columns)).copy()
    return df.dropna().copy()


def handle_missing_values_fill(df, column, method):
    """对数值字段的缺失值进行填充，返回填充后的 DataFrame。

    method 取值：
        "mean"            均值填充
        "median"          中位数填充
        "mode"            众数填充
        "custom=<数值>"   自定义数值填充
    """
    original = df[column] if column in df.columns else None
    series = _require_numerical(df, column)
    method_text = str(method).strip()
    method_key = method_text.lower()

    if method_key == "mean":
        fill_value = series.mean()
    elif method_key == "median":
        fill_value = series.median()
    elif method_key == "mode":
        values = series.dropna()
        if values.empty:
            raise ValueError(f"字段 {column} 没有可用于众数计算的数据")
        fill_value = _first_mode(values)
    elif method_key.startswith("custom="):
        try:
            fill_value = float(method_text.split("=", 1)[1])
        except ValueError as exc:
            raise ValueError("自定义填充值必须为数值") from exc
    else:
        raise ValueError("填充方法无效，可选：mean、median、mode、custom=<数值>")

    if pd.isna(fill_value):
        raise ValueError(f"字段 {column} 没有有效数据，无法计算填充值")

    result = df.copy()
    if original is not None and pd.api.types.is_numeric_dtype(original) \
            and not pd.api.types.is_bool_dtype(original):
        result[column] = original.fillna(fill_value)
    else:
        result[column] = series.fillna(fill_value)
    return result


def add_zscore_column(df, column):
    """Z-score 标准化转换，新增列 '<字段>_zscore'。"""
    series = _require_numerical(df, column)
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError(f"字段 {column} 标准差为 0 或数据不足，无法进行 Z-score 标准化")
    result = df.copy()
    result[f"{column}_zscore"] = (series - series.mean()) / std
    return result


def handle_outliers(df, column, method="iqr", action="mark", threshold=3.0):
    """异常值处理。

    method:  "iqr" 或 "zscore"（zscore 需要指定阈值）
    action:  "mark" 新增 '<字段>_outlier' 布尔标记列；
             "replace" 替换异常值（IQR 方法截断到上下界，Z-score 方法替换为中位数）
    """
    if method not in ("iqr", "zscore"):
        raise ValueError("异常值检测方法无效，可选：iqr、zscore")
    if action not in ("mark", "replace"):
        raise ValueError("异常值处理方式无效，可选：mark、replace")
    series = _require_numerical(df, column)

    if method == "iqr":
        lower, upper = iqr_bounds(series)
        mask = (series < lower) | (series > upper)
    else:
        if threshold is None or threshold <= 0:
            raise ValueError("Z-score 阈值必须大于 0")
        std = series.std()
        if pd.isna(std) or std == 0:
            raise ValueError(f"字段 {column} 标准差为 0，无法计算 Z-score")
        mask = ((series - series.mean()) / std).abs() > threshold
    mask = mask.fillna(False).astype(bool)

    result = df.copy()
    if action == "mark":
        result[f"{column}_outlier"] = mask
    elif method == "iqr":
        result[column] = series.clip(lower=lower, upper=upper)
    else:
        result[column] = series.mask(mask, series.median())
    return result
