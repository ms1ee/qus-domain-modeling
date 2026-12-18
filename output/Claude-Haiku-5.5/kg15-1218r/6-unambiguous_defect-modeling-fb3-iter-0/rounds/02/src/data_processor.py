"""Data content cleaning: missing values, outlier handling and Z-score normalization."""
import pandas as pd

from analysis import numeric_series, zscore_values, iqr_bounds

MISSING_FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill", "constant:<value>")
OUTLIER_ACTIONS = ("mark", "delete", "median", "cap")


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")


def missing_value_statistics(df: pd.DataFrame) -> dict:
    """Missing statistics by field and by record."""
    missing = df.isna()
    field_table = pd.DataFrame({
        "字段": [str(c) for c in df.columns],
        "缺失数": missing.sum().values.astype(int),
        "缺失率": missing.mean().values.astype(float),
    })
    record_counts = missing.sum(axis=1)
    distribution = record_counts.value_counts().sort_index()
    return {
        "field_table": field_table,
        "record_missing_distribution": distribution,
        "records_with_missing": int((record_counts > 0).sum()),
        "total_records": int(len(df)),
    }


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of a column.

    method: "mean", "median", "mode", "zero", "ffill", "bfill" or "constant:<value>".
    Returns a new DataFrame with the filled column.
    """
    _ensure_column(df, column)
    result = df.copy()
    series = result[column]
    text = str(method).strip()
    key = text.lower()

    if key in ("ffill", "bfill"):
        result[column] = series.ffill() if key == "ffill" else series.bfill()
        return result

    if key.startswith("constant:"):
        value = text[len("constant:"):]
        result[column] = series.fillna(value)
        return result

    if key == "mode":
        modes = series.dropna().mode()
        if modes.empty:
            raise ValueError("该字段全部为空，无法计算众数。")
        result[column] = series.fillna(modes.iloc[0])
        return result

    if key in ("mean", "median", "zero"):
        numeric = pd.to_numeric(series, errors="coerce")
        non_null = series.dropna()
        if len(non_null) and numeric.notna().sum() < len(non_null):
            raise ValueError(f"字段“{column}”不是数值型，无法使用 {key} 方式填充。")
        if key == "zero":
            fill = 0.0
        else:
            valid = numeric.dropna()
            if valid.empty:
                raise ValueError("该字段没有有效数值，无法计算统计量。")
            fill = float(valid.mean()) if key == "mean" else float(valid.median())
        result[column] = numeric.fillna(fill)
        return result

    raise ValueError(f"不支持的填充方法“{method}”，可选：{', '.join(MISSING_FILL_METHODS)}")


def delete_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """Delete records that have missing values in the given columns (all columns if None)."""
    if columns:
        for col in columns:
            _ensure_column(df, col)
    return df.dropna(subset=columns or None).reset_index(drop=True)


def handle_outliers(df: pd.DataFrame, column, mask: pd.Series, action: str) -> pd.DataFrame:
    """Handle detected outliers.

    action: "mark" adds a marker column, "delete" removes outlier rows,
    "median" replaces outliers with the median of normal values,
    "cap" clips outliers to the range of normal values.
    """
    _ensure_column(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式“{action}”。")
    mask = mask.reindex(df.index).fillna(False).astype(bool)
    result = df.copy()

    if action == "mark":
        result[f"{column}_异常标记"] = mask.values
        return result

    if action == "delete":
        return result.loc[~mask].reset_index(drop=True)

    numeric = pd.to_numeric(result[column], errors="coerce")
    normal = numeric[~mask].dropna()
    if normal.empty:
        raise ValueError("没有正常值可用于替换或截断。")

    if action == "median":
        numeric = numeric.mask(mask, float(normal.median()))
    else:
        low, high = float(normal.min()), float(normal.max())
        numeric = numeric.mask(mask & (numeric < low), low)
        numeric = numeric.mask(mask & (numeric > high), high)

    result[column] = numeric
    return result


def add_zscore_column(df: pd.DataFrame, column) -> pd.DataFrame:
    """Add a Z-score normalized column named "<column>_zscore"."""
    _ensure_column(df, column)
    result = df.copy()
    result[f"{column}_zscore"] = zscore_values(numeric_series(df, column))
    return result
