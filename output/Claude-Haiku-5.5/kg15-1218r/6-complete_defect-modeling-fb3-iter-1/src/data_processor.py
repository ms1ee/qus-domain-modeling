"""Data content cleaning: missing values, outlier handling and Z-score normalization."""

import pandas as pd

from analysis import iqr_bounds, numeric_series, require_column

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")


def handle_missing_values_fill(df, column, method):
    """
    Fill missing values of one column.
    method: 'mean' | 'median' | 'mode' | 'ffill' | 'bfill' | 'zero'
    Returns the filled DataFrame (a copy).
    """
    require_column(df, column)
    key = str(method).lower()
    if key not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if key == "mean":
        result[column] = series.fillna(numeric_series(df, column).mean())
    elif key == "median":
        result[column] = series.fillna(numeric_series(df, column).median())
    elif key == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError(f"字段 {column} 没有可用于众数填充的有效值。")
        result[column] = series.fillna(modes.iloc[0])
    elif key == "ffill":
        result[column] = series.ffill()
    elif key == "bfill":
        result[column] = series.bfill()
    elif key == "zero":
        numeric_series(df, column)
        result[column] = series.fillna(0)
    return result


def fill_constant(df, column, value):
    """Fill missing values of one column with a user-provided constant."""
    require_column(df, column)
    result = df.copy()
    result[column] = result[column].fillna(value)
    return result


def delete_missing_rows(df, columns=None):
    """Delete records that have missing values in the given columns (all columns if None)."""
    if columns is not None:
        for col in columns:
            require_column(df, col)
    return df.dropna(subset=list(columns) if columns else None).copy()


def missing_statistics(df):
    """
    Returns two tables:
      field_stats: 字段名, 缺失数, 缺失比例
      record_stats: 缺失字段数, 记录数
    """
    field_stats = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数": [int(v) for v in df.isna().sum().values],
        "缺失比例": [round(float(v), 4) for v in (df.isna().mean().values if len(df) else [0.0] * df.shape[1])],
    })
    per_record = df.isna().sum(axis=1)
    counts = per_record.value_counts().sort_index()
    record_stats = pd.DataFrame({
        "缺失字段数": [int(i) for i in counts.index],
        "记录数": [int(v) for v in counts.values],
    })
    return field_stats, record_stats


def handle_outliers(df, column, mode):
    """
    Outlier handling based on IQR bounds.
    mode: 'mark' (add marker column), 'clip' (cap to bounds),
          'median' (replace with median), 'missing' (replace with NaN)
    """
    require_column(df, column)
    series = numeric_series(df, column)
    lower, upper = iqr_bounds(df, column)
    outlier_mask = ((series < lower) | (series > upper)).fillna(False)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = outlier_mask.values
    elif mode == "clip":
        result[column] = series.clip(lower, upper).values
    elif mode == "median":
        result[column] = series.mask(outlier_mask, series.median()).values
    elif mode == "missing":
        result[column] = series.mask(outlier_mask).values
    else:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    return result


def zscore_normalize(df, column):
    """Add a column '<column>_zscore' with standardized values (z = (x - mean) / std)."""
    require_column(df, column)
    series = numeric_series(df, column)
    mean = series.mean()
    std = series.std()
    result = df.copy()
    new_column = f"{column}_zscore"
    if pd.isna(std) or std == 0:
        result[new_column] = series.where(series.isna(), 0.0).values
    else:
        result[new_column] = ((series - mean) / std).values
    return result
