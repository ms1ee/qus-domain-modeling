"""Missing value handling, z-score normalization and outlier processing."""

from typing import Tuple

import pandas as pd

from analysis import iqr_bounds, numeric_series

SUPPORTED_FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of one column.

    method: 'mean', 'median', 'mode', 'zero', 'ffill' or 'bfill'.
    Returns a new DataFrame with the filled column.
    """
    _check_column(df, column)
    if not isinstance(method, str):
        raise ValueError("填充方法必须是字符串。")
    method = method.strip().lower()
    if method not in SUPPORTED_FILL_METHODS:
        raise ValueError(f"不支持的填充方法: {method}")

    out = df.copy()
    series = out[column]
    if method in ("mean", "median"):
        numeric = pd.to_numeric(series, errors="coerce")
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有可用于计算的数值，无法填充。")
        out[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段全部为缺失值，无法计算众数。")
        out[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        out[column] = series.fillna(0)
    elif method == "ffill":
        out[column] = series.ffill()
    else:
        out[column] = series.bfill()
    return out


def missing_statistics(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Return (statistics by field, statistics by record)."""
    total = len(df)
    field_rows = []
    for column in df.columns:
        count = int(df[column].isna().sum())
        field_rows.append({
            "字段名": str(column),
            "缺失数": count,
            "缺失比例": round(count / total, 4) if total else 0.0,
        })
    field_df = pd.DataFrame(field_rows, columns=["字段名", "缺失数", "缺失比例"])

    per_record = df.isna().sum(axis=1)
    counts = per_record.value_counts().sort_index()
    record_df = pd.DataFrame({
        "缺失字段数": [int(i) for i in counts.index],
        "记录数": [int(v) for v in counts.values],
    }, columns=["缺失字段数", "记录数"])
    record_df["占比"] = (record_df["记录数"] / total).round(4) if total else 0.0
    return field_df, record_df


def delete_missing(df: pd.DataFrame, columns=None, how: str = "any") -> pd.DataFrame:
    """Drop records with missing values in the given columns (all columns if None)."""
    if how not in ("any", "all"):
        raise ValueError("删除方式必须是 any 或 all。")
    if columns is not None:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns, how=how).copy()


def zscore_normalize(df: pd.DataFrame, column: str, new_column=None) -> pd.DataFrame:
    """Add a Z-score normalized column: (x - mean) / std."""
    numeric = numeric_series(df, column)
    mean = numeric.mean()
    std = numeric.std()
    out = df.copy()
    name = new_column or f"{column}_zscore"
    if pd.notna(std) and std > 0:
        out[name] = (numeric - mean) / std
    else:
        out[name] = numeric * 0.0
    return out


def handle_outliers(df: pd.DataFrame, column: str, action: str = "mark",
                    replace_with: str = "clip") -> pd.DataFrame:
    """Process IQR outliers of a numerical column.

    action: 'mark' adds a boolean column marking outliers;
            'replace' replaces outliers.
    replace_with: 'clip' (set to IQR boundary) or 'median'.
    """
    numeric = numeric_series(df, column)
    lower, upper, _, _ = iqr_bounds(numeric)
    mask = ((numeric < lower) | (numeric > upper)).fillna(False).astype(bool)
    out = df.copy()
    if action == "mark":
        out[f"{column}_是否异常"] = mask.values
    elif action == "replace":
        if replace_with == "clip":
            out[column] = numeric.clip(lower, upper)
        elif replace_with == "median":
            median = numeric[~mask].median()
            out[column] = numeric.where(~mask, median)
        else:
            raise ValueError(f"不支持的替换方式: {replace_with}")
    else:
        raise ValueError(f"不支持的异常值处理方式: {action}")
    return out
