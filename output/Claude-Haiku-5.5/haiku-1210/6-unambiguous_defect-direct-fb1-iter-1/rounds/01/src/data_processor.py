"""Data format operations, cleaning transformations and missing-value handling."""
from __future__ import annotations

import re
import warnings
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from analysis import iqr_outlier_mask, numeric_series
from data_io import classify_column

SUPPORTED_FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero", "unknown")
DELIMITER_CANDIDATES = [(",", "逗号"), (";", "分号"), ("\t", "制表符"), (" ", "空格")]
QUOTE_MODES = ("none", "single", "double", "auto")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_space", "filter_special")
FORMAT_MODES = ("decimal", "percent", "scientific")
ISO_DATE_FORMAT = "%Y-%m-%d"
ISO_DATETIME_FORMAT = "%Y-%m-%dT%H:%M:%S"


def _ensure_column(df: pd.DataFrame, column) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def handle_missing_values_fill(df: pd.DataFrame, column, method: str) -> pd.DataFrame:
    """Return a copy of df with missing values of `column` filled by `method`.

    method: 'mean', 'median' (numeric only), 'mode', 'ffill', 'bfill', 'zero', 'unknown'.
    """
    _ensure_column(df, column)
    if not isinstance(method, str):
        raise TypeError("填充方法必须为字符串。")
    method = method.strip().lower()
    if method not in SUPPORTED_FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
            numeric = pd.to_numeric(series, errors="coerce")
            if numeric.isna().sum() != series.isna().sum():
                raise ValueError(f"字段“{column}”不是数值型字段，无法使用 {method} 填充。")
        else:
            numeric = series.astype(float)
        fill_value = numeric.mean() if method == "mean" else numeric.median()
        result[column] = numeric.fillna(fill_value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if not modes.empty:
            result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        result[column] = series.fillna(0)
    elif method == "unknown":
        result[column] = series.fillna("未知")
    return result


def drop_missing_rows(df: pd.DataFrame, columns: Optional[Sequence] = None) -> pd.DataFrame:
    """Delete records containing missing values in the given columns (default: all)."""
    cols = list(columns) if columns else list(df.columns)
    return df.dropna(subset=cols).reset_index(drop=True)


def detect_delimiter(series: pd.Series, sample_size: int = 200) -> Optional[str]:
    """Automatically recognise the most common delimiter (comma/semicolon/tab/space)."""
    sample = series.dropna().astype(str).head(sample_size)
    if sample.empty:
        return None
    best, best_score = None, 0
    for delim, _ in DELIMITER_CANDIDATES:
        score = int(sample.str.contains(delim, regex=False).sum())
        if score > best_score:
            best, best_score = delim, score
    return best


def quote_text(text: str, mode: str = "none") -> str:
    """Apply a text-marking mode: none, single quotes, double quotes, or CSV-style auto quoting."""
    if mode == "none":
        return text
    if mode == "single":
        return "'" + text.replace("'", "''") + "'"
    if mode == "double":
        return '"' + text.replace('"', '""') + '"'
    if mode == "auto":
        if any(ch in text for ch in ',;\t\n"'):
            return '"' + text.replace('"', '""') + '"'
        return text
    raise ValueError(f"不支持的文本标记模式：{mode}")


def split_column_to_rows(df: pd.DataFrame, column, delimiter: Optional[str] = None,
                         prefix: str = "", suffix: str = "", quote_mode: str = "none") -> pd.DataFrame:
    """Column-to-row conversion: each delimited element becomes its own row."""
    _ensure_column(df, column)
    if quote_mode not in QUOTE_MODES:
        raise ValueError(f"不支持的文本标记模式：{quote_mode}")
    delim = delimiter if delimiter is not None else (detect_delimiter(df[column]) or ",")
    parts_col = "__split_parts__"

    def _split(value):
        if pd.isna(value):
            return [None]
        text = str(value)
        pieces = text.split() if delim == " " else [p.strip() for p in text.split(delim)]
        pieces = [p for p in pieces if p != ""]
        return pieces if pieces else [None]

    def _decorate(item):
        if item is None:
            return None
        return quote_text(f"{prefix}{item}{suffix}", quote_mode)

    work = df.copy()
    work[parts_col] = work[column].map(_split)
    exploded = work.explode(parts_col, ignore_index=True)
    exploded[column] = exploded[parts_col].map(_decorate)
    return exploded.drop(columns=[parts_col]).reset_index(drop=True)


def rows_to_columns(df: pd.DataFrame, key_column, value_column, mode: str = "expand",
                    connector: str = ", ", prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion grouped by key_column.

    mode 'expand': values become columns value_column_1, value_column_2, ...
    mode 'join': values of each key are joined with connector into one cell.
    """
    _ensure_column(df, key_column)
    _ensure_column(df, value_column)
    if key_column == value_column:
        raise ValueError("聚合键字段与值字段不能相同。")
    if mode not in ("expand", "join"):
        raise ValueError(f"不支持的转换模式：{mode}")
    work = df[[key_column, value_column]].dropna(subset=[key_column]).copy()
    work["__value__"] = work[value_column].map(
        lambda v: None if pd.isna(v) else f"{prefix}{v}{suffix}")
    if mode == "join":
        valid = work.dropna(subset=["__value__"])
        joined = valid.groupby(key_column, sort=False)["__value__"].agg(
            lambda s: connector.join(str(x) for x in s))
        return joined.reset_index().rename(columns={"__value__": value_column})
    work["__seq__"] = work.groupby(key_column, sort=False).cumcount() + 1
    wide = work.pivot(index=key_column, columns="__seq__", values="__value__")
    wide.columns = [f"{value_column}_{int(c)}" for c in wide.columns]
    return wide.reset_index()


def map_enum_values(df: pd.DataFrame, column, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values using a key-value mapping; unmatched values are kept."""
    _ensure_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, column, mode: str = "decimal", decimals: int = 2) -> pd.DataFrame:
    """Numeric formatting: decimal rounding, percentage string, or scientific notation string."""
    _ensure_column(df, column)
    if mode not in FORMAT_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    numeric = pd.to_numeric(df[column], errors="coerce")
    invalid = df[column].notna() & numeric.isna()
    if invalid.any():
        raise ValueError(f"字段“{column}”中有 {int(invalid.sum())} 个值无法转换为数值。")
    result = df.copy()
    if mode == "decimal":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda x: f"{x * 100:.{decimals}f}%" if pd.notna(x) else None)
    else:
        result[column] = numeric.map(
            lambda x: f"{x:.{decimals}e}" if pd.notna(x) else None)
    return result


def standardize_dates(df: pd.DataFrame, column, date_format: str = ISO_DATE_FORMAT,
                      dayfirst: bool = False) -> pd.DataFrame:
    """Convert a date column to a unified textual format (default ISO 8601 date).
    Unparseable values are kept unchanged."""
    _ensure_column(df, column)
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce", dayfirst=dayfirst)
    invalid = original.notna() & parsed.isna()
    formatted = parsed.dt.strftime(date_format).astype(object)
    formatted[invalid.to_numpy()] = original[invalid].astype(str).to_numpy()
    formatted[original.isna().to_numpy()] = None
    result = df.copy()
    result[column] = formatted.to_numpy()
    return result


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip":
        return text.strip()
    if mode == "remove_space":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^0-9A-Za-z_\u4e00-\u9fff]", "", text)
    raise ValueError(f"不支持的字符串处理方式：{mode}")


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _ensure_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: _transform_text(str(v), mode) if pd.notna(v) else v)
    return result


def apply_format_rules(df: pd.DataFrame, rules: Optional[Dict]) -> pd.DataFrame:
    """Apply configured formatting rules: decimals, date_format, string_mode."""
    if not rules:
        return df.copy()
    result = df.copy()
    decimals = rules.get("decimals")
    date_format = rules.get("date_format")
    string_mode = rules.get("string_mode")
    for col in list(result.columns):
        series = result[col]
        kind = classify_column(series)
        if kind == "numerical" and decimals is not None and pd.api.types.is_numeric_dtype(series) \
                and not pd.api.types.is_bool_dtype(series):
            result[col] = series.round(int(decimals))
        elif kind == "date" and date_format:
            result = standardize_dates(result, col, date_format)
        elif kind == "categorical" and string_mode and pd.api.types.is_object_dtype(series):
            result = process_strings(result, col, string_mode)
    return result


def mark_outliers_iqr(df: pd.DataFrame, column, flag_column: Optional[str] = None) -> pd.DataFrame:
    """Add a boolean column marking IQR outliers."""
    flag = flag_column or f"{column}_异常标记"
    result = df.copy()
    result[flag] = iqr_outlier_mask(df, column).to_numpy()
    return result


def replace_outliers_iqr(df: pd.DataFrame, column, strategy: str = "bounds") -> pd.DataFrame:
    """Handle IQR outliers: 'bounds' (clip to IQR bounds), 'median', 'nan', or 'drop' (delete rows)."""
    from analysis import iqr_bounds
    values = numeric_series(df, column)
    mask = iqr_outlier_mask(df, column).to_numpy()
    if strategy == "drop":
        return df.loc[~mask].reset_index(drop=True)
    result = df.copy()
    if strategy == "bounds":
        lower, upper, _, _ = iqr_bounds(values)
        result[column] = values.clip(lower, upper)
    elif strategy == "median":
        median = float(values[~mask].median()) if (~mask).any() else float("nan")
        result[column] = values.mask(pd.Series(mask, index=values.index), median)
    elif strategy == "nan":
        result[column] = values.mask(pd.Series(mask, index=values.index), np.nan)
    else:
        raise ValueError(f"不支持的异常值处理方式：{strategy}")
    return result


def zscore_standardize(df: pd.DataFrame, column, threshold: float = 3.0) -> pd.DataFrame:
    """Z-score normalisation (population std). Adds '<col>_zscore' and a flag column
    '<col>_zscore_outlier' for |z| > threshold."""
    values = numeric_series(df, column)
    mean = values.mean()
    std = values.std(ddof=0)
    if std is None or np.isnan(std) or std == 0:
        z = pd.Series(np.nan, index=values.index)
    else:
        z = (values - mean) / std
    result = df.copy()
    result[f"{column}_zscore"] = z.round(6).to_numpy()
    result[f"{column}_zscore_outlier"] = (z.abs() > threshold).fillna(False).to_numpy()
    return result
