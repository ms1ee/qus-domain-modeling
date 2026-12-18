"""Data format operations, content cleaning and transformation utilities."""

from __future__ import annotations

import os
import re
import warnings
from datetime import datetime

import numpy as np
import pandas as pd

from src.analysis import iqr_summary, is_numeric_series

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
NUMERIC_FORMATS = ("decimal", "percent", "scientific")
OUTLIER_ACTIONS = ("mark", "clip", "nan")
QUOTE_MARKS = {"none": "", "single": "'", "double": '"'}


def _check_columns(df: pd.DataFrame, columns) -> None:
    missing = [str(c) for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"字段不存在：{', '.join(missing)}")


def _check_numeric(df: pd.DataFrame, column: str) -> None:
    _check_columns(df, [column])
    if not is_numeric_series(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段。")


def _to_text(value) -> str:
    if pd.isna(value):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of `column` with the given method. Returns a new DataFrame."""
    _check_columns(df, [column])
    if method not in FILL_METHODS:
        raise ValueError(f"不支持的填充方法：{method}，可选值：{', '.join(FILL_METHODS)}")
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not is_numeric_series(series):
            raise ValueError("均值/中位数填充仅适用于数值字段。")
        value = series.mean() if method == "mean" else series.median()
        if pd.isna(value):
            raise ValueError("该字段没有有效数值，无法计算填充值。")
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用的众数（全部为缺失值）。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        if not is_numeric_series(series):
            raise ValueError("零值填充仅适用于数值字段。")
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    return result


def drop_missing_rows(df: pd.DataFrame, columns: list[str] | None = None) -> pd.DataFrame:
    """Delete records with missing values in any (or the specified) fields."""
    if columns:
        _check_columns(df, columns)
        return df.dropna(subset=list(columns)).reset_index(drop=True)
    return df.dropna().reset_index(drop=True)


# ---------------------------------------------------------------- outliers

def handle_outliers(df: pd.DataFrame, column: str, action: str = "mark") -> pd.DataFrame:
    """Handle IQR outliers: mark (add flag column), clip to fences, or set to NaN."""
    _check_numeric(df, column)
    if action not in OUTLIER_ACTIONS:
        raise ValueError(f"不支持的异常值处理方式：{action}")
    summary = iqr_summary(df, column)
    series = df[column]
    mask = (series < summary["lower"]) | (series > summary["upper"])
    result = df.copy()
    if action == "mark":
        result[f"{column}_is_outlier"] = mask.astype(bool)
    elif action == "clip":
        result[column] = series.astype(float).clip(lower=summary["lower"], upper=summary["upper"])
    else:
        result[column] = series.astype(float).mask(mask)
    return result


def zscore_normalize(df: pd.DataFrame, column: str, new_column: str | None = None) -> pd.DataFrame:
    """Add a Z-score normalized column: (x - mean) / std (sample standard deviation)."""
    _check_numeric(df, column)
    series = df[column].astype(float)
    std = series.std()
    if pd.isna(std) or std == 0:
        raise ValueError("标准差为0或有效样本不足，无法进行Z-score标准化。")
    name = new_column or f"{column}_zscore"
    result = df.copy()
    result[name] = (series - series.mean()) / std
    return result


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df: pd.DataFrame, key_cols: list[str], value_col: str,
                  delimiter: str = ", ", prefix: str = "", suffix: str = "",
                  quote: str = "none") -> pd.DataFrame:
    """Aggregate value_col per key: each group yields one row whose value cell joins the values."""
    key_cols = list(key_cols)
    if not key_cols:
        raise ValueError("请至少指定一个聚合关键字段。")
    _check_columns(df, key_cols + [value_col])
    if value_col in key_cols:
        raise ValueError("值字段不能与关键字段相同。")
    if quote not in QUOTE_MARKS:
        raise ValueError(f"不支持的文本标记方式：{quote}")
    mark = QUOTE_MARKS[quote]
    records = []
    grouped = df.groupby(key_cols, sort=False, dropna=False)
    for key, group in grouped:
        key_values = key if isinstance(key, tuple) else (key,)
        items = [f"{prefix}{mark}{_to_text(v)}{mark}{suffix}" for v in group[value_col]]
        record = dict(zip(key_cols, key_values))
        record[value_col] = delimiter.join(items)
        records.append(record)
    return pd.DataFrame(records, columns=key_cols + [value_col])


def column_to_row(df: pd.DataFrame, columns: list[str], delimiter: str = ",",
                  connector: str = ":", prefix: str = "", suffix: str = "",
                  quote: str = "none", include_field_names: bool = True,
                  output_col: str = "转换结果") -> pd.DataFrame:
    """Row-by-row mode: each record's selected columns are merged into one text cell."""
    columns = list(columns)
    if not columns:
        raise ValueError("请至少选择一个需要转换的字段。")
    _check_columns(df, columns)
    if quote not in QUOTE_MARKS:
        raise ValueError(f"不支持的文本标记方式：{quote}")
    mark = QUOTE_MARKS[quote]
    texts = []
    for _, row in df[columns].iterrows():
        parts = []
        for col in columns:
            body = f"{mark}{_to_text(row[col])}{mark}"
            if include_field_names:
                body = f"{col}{connector}{body}"
            parts.append(f"{prefix}{body}{suffix}")
        texts.append(delimiter.join(parts))
    result = df.drop(columns=columns).copy()
    result[output_col] = texts
    return result


# ---------------------------------------------------------------- formatting

def load_mapping_file(path: str) -> dict[str, str]:
    """Load an enumeration mapping table. The first two columns are (original, new); first row is header."""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, dtype=str)
        elif ext == ".csv":
            table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        else:
            raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式。")
    except ImportError as exc:
        raise ValueError("读取该映射表需要额外的依赖库，请将其另存为 .xlsx 或 .csv。") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping: dict[str, str] = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.notna(key) and pd.notna(value):
            mapping[str(key).strip()] = str(value).strip()
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """Replace enumerated values of a column according to a key-value mapping."""
    _check_columns(df, [column])
    if not mapping:
        raise ValueError("映射表为空。")
    str_map = {str(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else str_map.get(str(v), v)
    )
    return result


def validate_date_format(fmt: str) -> None:
    """Raise ValueError if the date format string cannot be used."""
    if not fmt or not fmt.strip():
        raise ValueError("日期格式不能为空。")
    try:
        datetime.now().strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2,
                   mode: str = "decimal") -> pd.DataFrame:
    """Numeric formatting: decimal places (numeric), percentage or scientific notation (text)."""
    _check_numeric(df, column)
    if mode not in NUMERIC_FORMATS:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not 0 <= decimals <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    result = df.copy()
    series = df[column]
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = series.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardize a date column to the given format. Unparseable values become missing."""
    _check_columns(df, [column])
    validate_date_format(date_format)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    result = df.copy()
    result[column] = parsed.dt.strftime(date_format)
    return result


def _apply_string_mode(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    return re.sub(r"[^\w\s]", "", text).strip()


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    _check_columns(df, [column])
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else _apply_string_mode(str(v), mode)
    )
    return result


def apply_format_config(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Apply saved formatting rules (decimals, date standardization, string mode) to a copy of df."""
    result = df.copy()
    decimals = config.get("decimals")
    if decimals is not None:
        for col in result.columns:
            if is_numeric_series(result[col]):
                result[col] = result[col].round(int(decimals))
    date_format = config.get("date_format") or "%Y-%m-%d"
    for col in config.get("date_columns") or []:
        if col in result.columns:
            result = standardize_dates(result, col, date_format)
    string_mode = config.get("string_mode")
    if string_mode:
        for col in result.columns:
            if pd.api.types.is_object_dtype(result[col]):
                result = process_strings(result, col, string_mode)
    return result
