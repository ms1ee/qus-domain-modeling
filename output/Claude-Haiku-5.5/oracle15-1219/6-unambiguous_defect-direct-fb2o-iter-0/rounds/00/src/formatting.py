"""Data formatting: enum replacement, numeric formatting, date standardization, string processing."""
import os
import re
import warnings
from datetime import datetime

import pandas as pd

NUMBER_MODES = ("decimal", "percent", "scientific")
ISO_FORMATS = {"iso": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def load_mapping(path):
    """Load a key-value mapping table (first column: original, second column: new value)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
        table = table.fillna("")
    else:
        raise ValueError("映射表仅支持 CSV 或 Excel 文件。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        key_text = str(key).strip()
        if key_text == "":
            continue
        mapping[key_text] = value
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则。")
    return mapping


def replace_enum(df, column, mapping):
    """Replace enumerated values using a mapping dict. Unmapped values are kept."""
    _check_column(df, column)
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        if value in mapping:
            return mapping[value]
        return mapping.get(str(value), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Numeric formatting.

    mode 'decimal'    -> rounded numeric values,
    mode 'percent'    -> text such as '12.35%',
    mode 'scientific' -> text such as '1.23e+04'.
    """
    _check_column(df, column)
    if mode not in NUMBER_MODES:
        raise ValueError(f"不支持的数值格式：{mode}")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须是 0 到 10 之间的整数。")
    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if mode == "decimal":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    else:
        result[column] = numeric.map(
            lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df, column, fmt="iso"):
    """Standardize date values.

    fmt: 'iso' (YYYY-MM-DD), 'iso_datetime' (YYYY-MM-DDTHH:MM:SS), or a custom strftime pattern.
    """
    _check_column(df, column)
    pattern = ISO_FORMATS.get(fmt, fmt)
    try:
        datetime(2000, 1, 1).strftime(pattern)
    except ValueError as exc:
        raise ValueError(f"无效的日期格式：{fmt}") from exc
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(result[column], errors="coerce")
    formatted = parsed.dt.strftime(pattern)
    result[column] = formatted.where(parsed.notna(), None)
    return result


def process_strings(df, column, mode):
    """String processing: upper, lower, title, strip, remove_spaces, filter_special."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")

    def _apply(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    result = df.copy()
    result[column] = result[column].map(_apply)
    return result
