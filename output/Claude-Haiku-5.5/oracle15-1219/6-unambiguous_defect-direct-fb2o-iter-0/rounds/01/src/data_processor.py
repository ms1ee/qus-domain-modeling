"""Missing value handling and outlier handling for data cleaning."""
import numpy as np
import pandas as pd

import analysis as an

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
OUTLIER_ACTIONS = ("mark", "clip", "nan")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def missing_statistics(df):
    """Return (field_level_table, record_level_summary_dict)."""
    total = len(df)
    missing_counts = df.isna().sum()
    field = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": [int(v) for v in missing_counts.values],
    })
    field["缺失比例"] = [(int(v) / total) if total else 0.0 for v in missing_counts.values]
    records_with_missing = int(df.isna().any(axis=1).sum())
    summary = {
        "总记录数": total,
        "含缺失值的记录数": records_with_missing,
        "含缺失值的记录比例": (records_with_missing / total) if total else 0.0,
        "总缺失单元格数": int(df.isna().sum().sum()),
    }
    return field, summary


def handle_missing_values_fill(df, column, method):
    """Fill missing values of a column.

    method: 'mean', 'median', 'mode', 'zero', 'ffill', 'bfill'.
    Returns a new filled DataFrame.
    """
    _check_column(df, column)
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median", "zero"):
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError("均值、中位数或 0 填充仅适用于数值型字段。")
        if method == "zero":
            fill_value = 0
        elif method == "mean":
            fill_value = series.mean()
        else:
            fill_value = series.median()
        if pd.isna(fill_value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有有效值，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def delete_missing_rows(df, columns=None, how="any"):
    """Delete records with missing values in the given columns (all columns if None).

    how: 'any' removes a record if any checked field is missing,
         'all' removes a record only if all checked fields are missing.
    """
    if how not in ("any", "all"):
        raise ValueError("删除方式只能是 any 或 all。")
    if columns:
        for col in columns:
            _check_column(df, col)
    return df.dropna(subset=columns or None, how=how).reset_index(drop=True)


def handle_outliers(df, column, action):
    """Handle IQR outliers of a numerical column.

    action: 'mark' -> add a marker column,
            'clip' -> clip values to the IQR bounds,
            'nan'  -> replace outliers with missing values.
    """
    _check_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    result = df.copy()
    mask = an.outlier_mask(result[column])
    if action == "mark":
        result[f"{column}_异常标记"] = mask.values
    elif action == "clip":
        _, _, lower, upper = an.iqr_bounds(result[column])
        numeric = pd.to_numeric(result[column], errors="coerce")
        result[column] = numeric.clip(lower, upper)
    else:
        numeric = pd.to_numeric(result[column], errors="coerce")
        numeric = numeric.copy()
        numeric.loc[mask.values] = np.nan
        result[column] = numeric
    return result
