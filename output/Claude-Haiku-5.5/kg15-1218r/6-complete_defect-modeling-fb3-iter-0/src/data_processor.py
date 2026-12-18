"""Data content cleaning: missing values and outliers."""
import numpy as np
import pandas as pd

from analysis import iqr_bounds, iqr_outlier_mask, numeric_values

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_HANDLING = ("mark", "replace", "remove")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def handle_missing_values_fill(df, column, method):
    """Fill missing values of one column; returns the filled DataFrame (copy)."""
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式: {method}")
    out = df.copy()
    series = out[column]
    if method in ("mean", "median"):
        values = pd.to_numeric(series, errors="coerce")
        if values.notna().sum() == 0:
            raise ValueError("该字段不是数值型，无法使用均值或中位数填充")
        fill_value = values.mean() if method == "mean" else values.median()
        out[column] = values.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数")
        out[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        out[column] = series.fillna(0)
    elif method == "ffill":
        out[column] = series.ffill()
    else:
        out[column] = series.bfill()
    return out


def missing_statistics(df):
    """Return (by_field, by_record) missing statistics DataFrames."""
    total = len(df)
    counts = [int(df[column].isna().sum()) for column in df.columns]
    by_field = pd.DataFrame({
        "字段名": list(df.columns),
        "缺失数": counts,
        "缺失率": [round(c / total, 4) if total else 0.0 for c in counts],
    }, columns=["字段名", "缺失数", "缺失率"])
    row_missing = df.isna().sum(axis=1).to_numpy()
    indices = np.flatnonzero(row_missing > 0)
    by_record = pd.DataFrame({
        "记录序号": [int(i) + 1 for i in indices],
        "缺失字段数": [int(row_missing[i]) for i in indices],
    }, columns=["记录序号", "缺失字段数"])
    return by_field, by_record


def missing_summary(df):
    """Overall missing statistics for the DataFrame."""
    total_cells = int(df.size)
    missing_cells = int(df.isna().sum().sum())
    records = len(df)
    records_with_missing = int((df.isna().sum(axis=1) > 0).sum())
    return {
        "total_cells": total_cells,
        "missing_cells": missing_cells,
        "missing_cell_ratio": missing_cells / total_cells if total_cells else 0.0,
        "records": records,
        "records_with_missing": records_with_missing,
        "missing_record_ratio": records_with_missing / records if records else 0.0,
    }


def drop_missing_rows(df, subset=None):
    """Delete records with missing values (all columns, or only the given subset)."""
    if subset:
        for column in subset:
            _check_column(df, column)
        return df.dropna(subset=subset).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


def drop_missing_columns(df, threshold):
    """Delete fields whose missing rate is strictly greater than threshold."""
    if not 0 <= threshold <= 1:
        raise ValueError("缺失率阈值必须在 0 到 1 之间")
    ratio = df.isna().mean()
    to_drop = ratio[ratio > threshold].index.tolist()
    return df.drop(columns=to_drop)


def handle_outliers(df, column, handling):
    """Handle IQR outliers: mark (new flag column), replace (clip to bounds) or remove."""
    if handling not in OUTLIER_HANDLING:
        raise ValueError(f"不支持的异常值处理方式: {handling}")
    mask = iqr_outlier_mask(df, column)
    out = df.copy()
    if handling == "mark":
        out[f"{column}_异常标记"] = mask.to_numpy()
    elif handling == "replace":
        lower, upper = iqr_bounds(df, column)
        values = numeric_values(df, column)
        out[column] = values.clip(lower, upper)
    else:
        out = out.loc[~mask.to_numpy()].reset_index(drop=True)
    return out


def zscore_normalize(df, column):
    """Add a Z-score normalized column named '<column>_Z标准化'."""
    values = numeric_values(df, column)
    mean = values.mean()
    std = values.std(ddof=0)
    out = df.copy()
    if std is None or np.isnan(std) or std == 0:
        normalized = pd.Series(0.0, index=out.index)
        normalized[values.isna()] = np.nan
    else:
        normalized = (values - mean) / std
    out[f"{column}_Z标准化"] = normalized
    return out
