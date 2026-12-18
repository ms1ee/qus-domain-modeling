"""Data formatting module: enum replacement, number/date/string formatting."""
import os
import re
import warnings

import pandas as pd

from data_import import infer_field_type

NUMBER_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在: {column}")


def load_mapping_table(path):
    """Load a key-value mapping table (csv/xlsx; first column original, second column new)."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 csv、xlsx、xls 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值")
    table = table.iloc[:, :2].dropna(subset=[table.columns[0]])
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        key = str(old).strip()
        mapping[key] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效条目")
    return mapping


def replace_enum_values(df, column, mapping):
    """Replace enumerated values using the mapping; unmapped values are kept."""
    _check_column(df, column)
    out = df.copy()
    out[column] = out[column].map(
        lambda v: v if pd.isna(v) else mapping.get(str(v).strip(), v)
    )
    return out


def format_numeric(df, column, decimal_places=2, number_format="fixed"):
    """Format numbers: fixed decimals (numeric), percentage or scientific notation (text)."""
    _check_column(df, column)
    if number_format not in NUMBER_FORMATS:
        raise ValueError(f"不支持的数值格式: {number_format}")
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0-10 之间的整数")
    out = df.copy()
    values = pd.to_numeric(out[column], errors="coerce")
    if number_format == "fixed":
        out[column] = values.round(decimal_places)
    elif number_format == "percent":
        out[column] = values.map(
            lambda v: v if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    else:
        out[column] = values.map(
            lambda v: v if pd.isna(v) else f"{v:.{decimal_places}e}"
        )
    return out


def standardize_dates(df, column, date_format="%Y-%m-%d"):
    """Parse dates and output them in the given format; unparsable values are kept."""
    _check_column(df, column)
    if not date_format:
        raise ValueError("日期格式不能为空")
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    out[column] = formatted.where(parsed.notna(), out[column])
    return out


def _string_transform(value, mode):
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


def process_strings(df, column, mode):
    """String processing: case conversion, space removal, special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式: {mode}")
    out = df.copy()
    out[column] = out[column].map(lambda v: _string_transform(v, mode))
    return out


def apply_formatting_rule(df, rule):
    """Apply a formatting rule dict to the DataFrame according to each field's type.

    rule keys: columns (list or None = all), decimal_places, number_format,
    date_format, string_mode.
    """
    if not rule:
        return df
    out = df.copy()
    columns = rule.get("columns") or list(out.columns)
    for column in columns:
        if column not in out.columns:
            continue
        kind = infer_field_type(out[column])
        if kind == "numerical" and (rule.get("decimal_places") is not None or rule.get("number_format")):
            decimals = rule.get("decimal_places")
            decimals = 2 if decimals is None else decimals
            out = format_numeric(out, column, decimals, rule.get("number_format") or "fixed")
        elif kind == "date" and rule.get("date_format"):
            out = standardize_dates(out, column, rule["date_format"])
        elif kind == "categorical" and rule.get("string_mode"):
            out = process_strings(out, column, rule["string_mode"])
    return out
