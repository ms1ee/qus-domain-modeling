"""Data formatting module: enumerated value replacement, numeric formatting,
ISO 8601 date standardization, string processing and export formatting rules."""

import re
import warnings
from dataclasses import dataclass, field

import pandas as pd

from analysis import determine_data_type, to_numeric_series, TYPE_NUMERICAL, TYPE_DATE, TYPE_TEXT

NUMBER_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "trim", "remove_spaces", "filter_special")
ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class FormattingRule:
    """Formatting configuration applied to data (e.g. during export)."""
    decimal_places: int = 2
    number_format: str = "fixed"
    date_format: str = "ISO"
    string_processing_mode: str = "none"
    mappings: dict = field(default_factory=dict)  # column name -> {old: new}


def _check_column(df, column):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("输入数据必须为 DataFrame 类型。")
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def parse_mapping_text(text):
    """Parse 'key=value' pairs separated by commas (or semicolons)."""
    if not text or not text.strip():
        raise ValueError("映射内容不能为空。")
    mapping = {}
    for item in re.split(r"[,，;；]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射项 '{item}' 格式错误，应为 原值=新值。")
        key, value = item.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空。")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("未解析到有效的映射项。")
    return mapping


def replace_enumerated_values(df, column, mapping):
    """Replace enumerated values of a field according to mapping."""
    _check_column(df, column)
    result = df.copy()
    result[column] = result[column].apply(
        lambda v: mapping.get(str(v), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df, column, decimal_places=2, number_format="fixed"):
    """Format a numerical field: fixed decimals, percentage or scientific notation."""
    _check_column(df, column)
    if not isinstance(decimal_places, int) or decimal_places < 0:
        raise ValueError("小数位数必须为非负整数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式仅支持 fixed、percent、scientific。")
    numeric = to_numeric_series(df[column])
    result = df.copy()
    if number_format == "fixed":
        result[column] = numeric.round(decimal_places)
    elif number_format == "percent":
        result[column] = numeric.apply(
            lambda v: f"{v * 100:.{decimal_places}f}%" if pd.notna(v) else None)
    else:
        result[column] = numeric.apply(
            lambda v: f"{v:.{decimal_places}e}" if pd.notna(v) else None)
    return result


def standardize_dates(df, column):
    """Convert date values to ISO 8601 (YYYY-MM-DD). Unparseable values are kept."""
    _check_column(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    values = []
    for original, converted in zip(df[column].tolist(), parsed.tolist()):
        if pd.notna(converted):
            values.append(converted.strftime(ISO_DATE_FORMAT))
        else:
            values.append(original)
    result = df.copy()
    result[column] = values
    return result


def process_strings(df, column, mode):
    """String processing: upper, lower, title, trim, remove_spaces, filter_special."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式不合法。")

    def _process(value):
        if pd.isna(value):
            return value
        text = str(value)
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
        if mode == "filter_special":
            return re.sub(r"[^\w\s]", "", text)
        return text

    result = df.copy()
    result[column] = result[column].apply(_process)
    return result


def apply_formatting_rule(df, rule):
    """Apply a FormattingRule to all suitable fields of df (returns a copy)."""
    result = df.copy()
    for col in list(result.columns):
        mapping = rule.mappings.get(str(col))
        if mapping:
            result = replace_enumerated_values(result, col, mapping)
        data_type = determine_data_type(result[col])
        if data_type == TYPE_NUMERICAL:
            result = format_numeric(result, col, rule.decimal_places, rule.number_format)
        elif data_type == TYPE_DATE:
            result = standardize_dates(result, col)
        elif data_type == TYPE_TEXT and rule.string_processing_mode != "none":
            result = process_strings(result, col, rule.string_processing_mode)
    return result
