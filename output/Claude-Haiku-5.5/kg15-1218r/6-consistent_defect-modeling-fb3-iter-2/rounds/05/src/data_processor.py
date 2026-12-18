"""Data format operations: row/column transformation, enumerated value mapping,
numeric / date / string formatting, and missing value handling."""
from __future__ import annotations

import re
import warnings

import numpy as np
import pandas as pd

from src.data_io import (DATE_TYPE, NUMERIC_TYPE, TEXT_TYPE, classify_column,
                         to_numeric_lenient)
from src.models import FormattingRule

MARK_NONE = "none"
MARK_SINGLE = "single"
MARK_DOUBLE = "double"
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "filter_special")
ROW_COLUMN_DELIMITER = ","
MODE_ALIASES = {"mode", "most_frequent", "众数"}


def _to_text(value) -> str:
    return "" if pd.isna(value) else str(value)


def _apply_marking(text: str, mode: str) -> str:
    if mode == MARK_SINGLE:
        return "'" + text.replace("'", "''") + "'"
    if mode == MARK_DOUBLE:
        return '"' + text.replace('"', '""') + '"'
    if mode == MARK_NONE:
        return text
    raise ValueError("文本标记模式无效。")


def most_frequent_value(values: pd.Series):
    """Most frequent non-missing value; ties are resolved by first appearance."""
    non_null = values.dropna()
    if non_null.empty:
        return np.nan
    counts = non_null.value_counts(sort=False)
    best = None
    best_count = -1
    for value in pd.unique(non_null):
        count = int(counts[value])
        if count > best_count:
            best = value
            best_count = count
    return best


# ---------------------------------------------------------------- missing values

def handle_missing_values_fill(df: pd.DataFrame, column: str, method: str) -> pd.DataFrame:
    """Fill missing values of a numerical field.

    method: "mean", "median", "mode" (aliases "most_frequent", "众数"),
    or "custom:<number>". Returns the filled DataFrame (a copy).
    """
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    if classify_column(df[column]) != NUMERIC_TYPE:
        raise ValueError("缺失值填充仅适用于数值字段。")
    result = df.copy()
    values = to_numeric_lenient(result[column])
    method_key = str(method).strip()
    method_lower = method_key.lower()
    if method_lower == "mean":
        fill_value = values.mean()
    elif method_lower == "median":
        fill_value = values.median()
    elif method_lower in MODE_ALIASES or method_key in MODE_ALIASES:
        fill_value = most_frequent_value(values)
    elif method_lower.startswith("custom:"):
        raw = method_key[len("custom:"):]
        try:
            fill_value = float(raw)
        except ValueError as exc:
            raise ValueError(f"自定义填充值必须为数字：{raw}") from exc
    else:
        raise ValueError(f"不支持的填充方式：{method}")
    if pd.isna(fill_value):
        raise ValueError("该字段没有可用于计算填充值的非缺失数据。")
    result[column] = values.fillna(fill_value)
    return result


def drop_missing_rows(df: pd.DataFrame, columns=None) -> pd.DataFrame:
    """Delete records containing missing values (in the given columns, or all columns)."""
    return df.dropna(subset=columns).reset_index(drop=True)


# ---------------------------------------------------------------- row / column transformation

def row_to_column(df: pd.DataFrame, key_field: str, value_field: str,
                  delimiter: str = ",", connector: str = "",
                  prefix: str = "", suffix: str = "") -> pd.DataFrame:
    """Row-to-column conversion: group by key and aggregate values into one text per key.

    Output columns: key_field and "合并结果". Each value is wrapped by prefix/suffix and
    the values are joined by `delimiter`. `connector` is inserted between the key and the
    aggregated text in the "合并结果" column.
    """
    if key_field not in df.columns or value_field not in df.columns:
        raise KeyError("聚合键字段或值字段不存在。")
    rows = []
    for key, group in df.groupby(key_field, sort=False, dropna=False):
        items = [f"{prefix}{_to_text(v)}{suffix}" for v in group[value_field]]
        key_text = _to_text(key)
        rows.append({key_field: key_text,
                     "合并结果": f"{key_text}{connector}{delimiter.join(items)}"})
    return pd.DataFrame(rows, columns=[key_field, "合并结果"])


def column_to_row(df: pd.DataFrame, columns, connector: str = "",
                  prefix: str = "", suffix: str = "", marking: str = MARK_NONE) -> pd.DataFrame:
    """Column-to-row conversion (row-by-row mode): each record becomes one text line.

    Cell values of the selected columns are wrapped by prefix/suffix, optionally
    marked with quotes, optionally labelled as "column<connector>value", and joined
    by a comma (always comma). Output has a single column "行文本".
    """
    for c in columns:
        if c not in df.columns:
            raise KeyError(f"字段不存在：{c}")
    lines = []
    for _, row in df[list(columns)].iterrows():
        cells = []
        for col in columns:
            value = _apply_marking(f"{prefix}{_to_text(row[col])}{suffix}", marking)
            if connector:
                value = f"{col}{connector}{value}"
            cells.append(value)
        lines.append(ROW_COLUMN_DELIMITER.join(cells))
    return pd.DataFrame({"行文本": lines})


# ---------------------------------------------------------------- formatting

def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """Replace enumerated values using an interactively entered key=value mapping."""
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")
    str_map = {str(k): v for k, v in mapping.items()}
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if pd.isna(v) else str_map.get(str(v), v))
    return result


def format_numeric(df: pd.DataFrame, columns, decimal_places: int = 2,
                   percentage: bool = False, scientific: bool = False) -> pd.DataFrame:
    """Numerical formatting: decimal places, percentage display or scientific notation."""
    if decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    result = df.copy()
    for col in columns:
        if col not in result.columns:
            raise KeyError(f"字段不存在：{col}")
        values = to_numeric_lenient(result[col])
        if percentage:
            result[col] = values.map(
                lambda x: None if pd.isna(x) else f"{x * 100:.{decimal_places}f}%")
        elif scientific:
            result[col] = values.map(
                lambda x: None if pd.isna(x) else f"{x:.{decimal_places}E}")
        else:
            result[col] = values.round(decimal_places)
    return result


def standardize_dates(df: pd.DataFrame, columns, include_time: bool = False) -> pd.DataFrame:
    """Standardize date fields to ISO 8601 (YYYY-MM-DD, or YYYY-MM-DDTHH:MM:SS)."""
    fmt = "%Y-%m-%dT%H:%M:%S" if include_time else "%Y-%m-%d"
    result = df.copy()
    for col in columns:
        if col not in result.columns:
            raise KeyError(f"字段不存在：{col}")
        original = result[col]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(original, errors="coerce")
        result[col] = [
            p.strftime(fmt) if pd.notna(p) else (None if pd.isna(o) else o)
            for p, o in zip(parsed, original)
        ]
    return result


def process_strings(df: pd.DataFrame, columns, mode: str) -> pd.DataFrame:
    """String processing: case conversion, space removal, special character filtering."""
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")

    def _proc(v):
        if not isinstance(v, str):
            return v
        if mode == "upper":
            return v.upper()
        if mode == "lower":
            return v.lower()
        if mode == "title":
            return v.title()
        if mode == "strip_spaces":
            return re.sub(r"\s+", "", v)
        return re.sub(r"[^\w\s]", "", v)  # filter_special

    result = df.copy()
    for col in columns:
        if col not in result.columns:
            raise KeyError(f"字段不存在：{col}")
        result[col] = result[col].map(_proc)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a configured FormattingRule to all relevant fields of a dataset."""
    kinds = {c: classify_column(df[c]) for c in df.columns}
    result = df.copy()
    for col, mapping in rule.mappings.items():
        if col in result.columns:
            result = replace_enum_values(result, col, mapping)
    numeric_cols = [c for c, k in kinds.items() if k == NUMERIC_TYPE]
    if numeric_cols:
        result = format_numeric(result, numeric_cols, rule.decimal_places,
                                rule.percentage, rule.scientific_notation)
    date_cols = [c for c, k in kinds.items() if k == DATE_TYPE]
    if date_cols:
        result = standardize_dates(result, date_cols, rule.date_include_time)
    text_cols = [c for c, k in kinds.items() if k == TEXT_TYPE]
    if rule.string_processing_mode in STRING_MODES and text_cols:
        result = process_strings(result, text_cols, rule.string_processing_mode)
    return result
