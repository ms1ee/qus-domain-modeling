"""Missing value handling, outlier handling and shared numeric helpers."""
from typing import Dict, List, Optional

import pandas as pd

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_MODES = ("mark", "clip", "nan", "delete")


def _ensure_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def numeric_values(df: pd.DataFrame, column: str) -> pd.Series:
    """Return the column as float values; raise ValueError if it is not numeric."""
    _ensure_column(df, column)
    series = df[column]
    if pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 是布尔类型，不能作为数值字段使用。")
    if pd.api.types.is_numeric_dtype(series):
        return series.astype(float)
    converted = pd.to_numeric(series, errors="coerce")
    total = int(series.notna().sum())
    if total == 0:
        raise ValueError(f"字段 {column} 没有有效数据。")
    if converted.notna().sum() / total < 0.9:
        raise ValueError(f"字段 {column} 不是数值类型。")
    return converted.astype(float)


def missing_statistics(df: pd.DataFrame) -> Dict[str, object]:
    """Missing value statistics by field and by record."""
    total_rows = len(df)
    total_cols = len(df.columns)
    missing_counts = [int(df[c].isna().sum()) for c in df.columns]
    by_field = pd.DataFrame({"字段": [str(c) for c in df.columns], "缺失数量": missing_counts})
    by_field["缺失率"] = [(cnt / total_rows) if total_rows else 0.0 for cnt in missing_counts]

    per_record = df.isna().sum(axis=1).astype(int).values
    by_record = pd.DataFrame({
        "记录序号": list(df.index),
        "缺失字段数": per_record,
        "缺失率": (per_record / total_cols) if total_cols else 0.0,
    })
    return {
        "by_field": by_field,
        "by_record": by_record,
        "records_with_missing": int((per_record > 0).sum()),
    }


def drop_missing_records(df: pd.DataFrame, columns: Optional[List[str]] = None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (all columns if None)."""
    if columns:
        for column in columns:
            _ensure_column(df, column)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of one column. Returns a new DataFrame."""
    _ensure_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方式：{method}")
    result = df.copy()
    series = result[column]
    if method == "mean":
        value = numeric_values(df, column).mean()
        result[column] = series.fillna(value)
    elif method == "median":
        value = numeric_values(df, column).median()
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            return result
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def handle_outliers(df: pd.DataFrame, column: str, mode: str, lower: float, upper: float) -> pd.DataFrame:
    """Mark, clip, blank or delete outliers outside [lower, upper]."""
    if mode not in OUTLIER_MODES:
        raise ValueError(f"不支持的异常值处理方式：{mode}")
    values = numeric_values(df, column)
    mask = ((values < lower) | (values > upper)).fillna(False)
    result = df.copy()
    if mode == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif mode == "clip":
        result[column] = values.clip(lower=lower, upper=upper).values
    elif mode == "nan":
        result[column] = values.mask(mask).values
    elif mode == "delete":
        result = result.loc[~mask.values].reset_index(drop=True)
    return result
