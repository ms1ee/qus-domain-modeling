"""Data format operations (mapping, numeric/date/string formatting) and missing value handling."""
import os
from dataclasses import dataclass
from typing import Optional

import numpy as np
import pandas as pd
from pandas.api import types as ptypes

FILL_METHODS = ("mean", "median", "mode", "zero", "ffill", "bfill")
CONSTANT_PREFIX = "constant:"
STRING_MODES = ("upper", "lower", "title", "trim", "nospace", "nospecial")


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    percentage_format: bool = False
    scientific_notation: bool = False
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _is_numeric(series: pd.Series) -> bool:
    return ptypes.is_numeric_dtype(series) and not ptypes.is_bool_dtype(series)


# ---------------------------------------------------------------- missing values

def missing_statistics_by_field(df: pd.DataFrame) -> pd.DataFrame:
    total = len(df)
    rows = []
    for col in df.columns:
        count = int(df[col].isna().sum())
        rows.append({
            "字段": str(col),
            "缺失数": count,
            "缺失比例": round(count / total, 4) if total else 0.0,
        })
    return pd.DataFrame(rows, columns=["字段", "缺失数", "缺失比例"])


def missing_statistics_by_record(df: pd.DataFrame) -> pd.DataFrame:
    """Records containing at least one missing value."""
    missing_count = df.isna().sum(axis=1)
    ratio = missing_count / max(df.shape[1], 1)
    result = pd.DataFrame({
        "行号": df.index,
        "缺失字段数": missing_count.values,
        "缺失比例": np.round(ratio.values, 4),
    })
    return result[result["缺失字段数"] > 0].reset_index(drop=True)


def drop_missing_rows(df: pd.DataFrame, subset=None) -> pd.DataFrame:
    """Delete records that have missing values in the given subset (default: all fields)."""
    return df.dropna(subset=subset).reset_index(drop=True)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """Fill missing values of one field.

    method: 'mean', 'median', 'mode', 'zero', 'ffill', 'bfill' or 'constant:<value>'.
    Returns a new DataFrame.
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    if method in ("mean", "median"):
        if not _is_numeric(series):
            raise ValueError("均值/中位数填充仅适用于数值型字段。")
        value = series.mean() if method == "mean" else series.median()
        result[column] = series.fillna(value)
    elif method == "mode":
        modes = series.mode(dropna=True)
        if modes.empty:
            raise ValueError("该字段没有可用于众数填充的非缺失值。")
        result[column] = series.fillna(modes.iloc[0])
    elif method == "zero":
        if not _is_numeric(series):
            raise ValueError("0填充仅适用于数值型字段。")
        result[column] = series.fillna(0)
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif isinstance(method, str) and method.startswith(CONSTANT_PREFIX):
        constant = method[len(CONSTANT_PREFIX):]
        result[column] = series.fillna(constant)
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    return result


# ---------------------------------------------------------------- enumerations

def load_mapping_table(path: str) -> dict:
    """Load a key-value mapping table: column 1 = original value, column 2 = new value."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .xlsx/.xls/.csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第1列为原值，第2列为新值。")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效条目。")
    return mapping


def replace_enumerated_values(df, column, mapping: dict) -> pd.DataFrame:
    _check_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_map)
    return result


# ---------------------------------------------------------------- formatting

def format_numeric(df, column, decimal_places=2, percentage=False, scientific=False) -> pd.DataFrame:
    """Format a numeric field: decimal places, percentage or scientific notation."""
    _check_column(df, column)
    if not _is_numeric(df[column]):
        raise ValueError("数值格式化仅适用于数值型字段。")
    if decimal_places is None or not (0 <= int(decimal_places) <= 10):
        raise ValueError("小数位数必须在 0 到 10 之间。")
    places = int(decimal_places)
    result = df.copy()
    series = df[column]
    if percentage:
        result[column] = series.map(lambda x: np.nan if pd.isna(x) else f"{x * 100:.{places}f}%")
    elif scientific:
        result[column] = series.map(lambda x: np.nan if pd.isna(x) else f"{x:.{places}e}")
    else:
        result[column] = series.round(places)
    return result


def standardize_dates(df, column, date_format: str) -> pd.DataFrame:
    """Standardize date values to the given strftime format; unparsable values are kept."""
    _check_column(df, column)
    result = df.copy()
    original = df[column]
    parsed = pd.to_datetime(original, errors="coerce")
    out = original.astype(object).copy()
    mask = parsed.notna()
    out.loc[mask] = parsed[mask].dt.strftime(date_format)
    result[column] = out
    return result


def process_strings(df, column, mode: str) -> pd.DataFrame:
    """String processing: upper/lower/title case, trim, remove spaces, filter special characters."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理模式。")
    result = df.copy()
    series = df[column]
    mask = series.notna()
    text = series[mask].astype(str)
    if mode == "upper":
        text = text.str.upper()
    elif mode == "lower":
        text = text.str.lower()
    elif mode == "title":
        text = text.str.title()
    elif mode == "trim":
        text = text.str.strip()
    elif mode == "nospace":
        text = text.str.replace(r"\s+", "", regex=True)
    else:
        text = text.str.replace(r"[^\w\s]", "", regex=True)
    out = series.astype(object).copy()
    out.loc[mask] = text
    result[column] = out
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a combined formatting rule to all applicable columns."""
    result = df.copy()
    for col in list(result.columns):
        series = result[col]
        if _is_numeric(series) and (rule.decimal_places is not None
                                    or rule.percentage_format or rule.scientific_notation):
            places = rule.decimal_places if rule.decimal_places is not None else 2
            result = format_numeric(result, col, places, rule.percentage_format, rule.scientific_notation)
        elif ptypes.is_datetime64_any_dtype(series) and rule.date_format:
            result = standardize_dates(result, col, rule.date_format)
        elif series.dtype == object and rule.string_processing_mode:
            result = process_strings(result, col, rule.string_processing_mode)
    return result
