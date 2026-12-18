"""Data formatting module: enumerated replacement, numeric/date/string formatting and rule application."""

import os
import re
import warnings
from dataclasses import dataclass
from typing import Optional

import pandas as pd

from analysis import require_column
from excel_io import infer_data_type

NUMBER_FORMATS = ("none", "decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "trim", "remove_spaces", "filter_special")


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    number_format: str = "none"
    date_format: Optional[str] = None
    string_processing_mode: str = "none"
    mapping_path: Optional[str] = None


def load_mapping_table(path):
    """Load a key-value mapping table (first column original value, second column new value)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        table = pd.read_excel(path)
    elif ext == ".csv":
        try:
            table = pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            table = pd.read_csv(path, encoding="gbk")
    else:
        raise ValueError("映射表仅支持 xlsx、xls 或 csv 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[_mapping_key(key)] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def _mapping_key(value):
    if isinstance(value, float) and value.is_integer():
        return str(int(value)).strip()
    return str(value).strip()


def replace_enumerated(df, column, mapping):
    """Replace enumerated values in a column using the mapping dictionary. Unmapped values are kept."""
    require_column(df, column)
    result = df.copy()

    def _swap(value):
        if pd.isna(value):
            return value
        return mapping.get(_mapping_key(value), value)

    result[column] = df[column].map(_swap)
    return result


def format_numeric(df, column, number_format, decimal_places=None):
    """
    number_format:
      'none' / 'decimal' -> numeric values rounded to decimal_places
      'percent'          -> strings like '12.35%'
      'scientific'       -> strings like '1.23e+04'
    """
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{number_format}")
    require_column(df, column)
    values = pd.to_numeric(df[column], errors="coerce")
    decimals = decimal_places
    if number_format in ("none", "decimal"):
        return values if decimals is None else values.round(decimals)
    if decimals is None:
        decimals = 2
    if number_format == "percent":
        return values.map(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    return values.map(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """Parse dates in a column and output them with date_format. Unparseable values are kept unchanged."""
    require_column(df, column)
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            parsed = pd.to_datetime(original, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            parsed = pd.to_datetime(original, errors="coerce")
    failed = parsed.isna() & original.notna()
    if date_format:
        formatted = parsed.dt.strftime(date_format)
    else:
        formatted = parsed
    result = df.copy()
    result[column] = formatted.where(~failed, original).values
    return result


def process_strings(df, column, mode):
    """
    String processing for a column.
    mode: upper | lower | title | trim | remove_spaces | filter_special
    """
    if mode not in STRING_MODES or mode == "none":
        if mode == "none":
            return df.copy()
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    require_column(df, column)
    funcs = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "trim": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^\w\s]|_", "", s),
    }
    func = funcs[mode]
    result = df.copy()
    result[column] = df[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return result


def apply_formatting_rule(df, rule):
    """Apply a FormattingRule to every applicable column of df and return a new DataFrame."""
    if rule.number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式：{rule.number_format}")
    if rule.string_processing_mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{rule.string_processing_mode}")
    if rule.decimal_places is not None and not (0 <= int(rule.decimal_places) <= 10):
        raise ValueError("小数位数必须在 0-10 之间。")

    result = df.copy()
    kinds = {col: infer_data_type(df[col]) for col in df.columns}
    mapping = load_mapping_table(rule.mapping_path) if rule.mapping_path else None
    for col in df.columns:
        kind = kinds[col]
        if mapping is not None and kind == "categorical":
            result = replace_enumerated(result, col, mapping)
        if kind == "numerical" and (rule.number_format != "none" or rule.decimal_places is not None):
            result[col] = format_numeric(result, col, rule.number_format, rule.decimal_places).values
        elif kind == "date" and rule.date_format:
            result = standardize_dates(result, col, rule.date_format)
        elif kind == "categorical" and rule.string_processing_mode != "none":
            result = process_strings(result, col, rule.string_processing_mode)
    return result
