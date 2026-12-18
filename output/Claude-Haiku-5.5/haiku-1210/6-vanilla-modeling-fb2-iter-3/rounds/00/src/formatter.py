"""数据格式化模块：枚举映射替换、数值格式化、日期标准化、字符串处理与综合格式化规则。"""

import os
import re
import warnings
from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from utils import is_numeric_column, require_column

NUMERIC_FORMATS = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "nospace", "filter")
ISO_DATE_FORMAT = "%Y-%m-%d"
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff\s]")


@dataclass
class FormattingRule:
    """综合格式化规则。"""
    decimal_places: int | None = None
    numeric_format: str | None = None
    date_format: str | None = None
    string_mode: str | None = None


def validate_date_format(date_format: str) -> str:
    """校验日期格式：'ISO' 表示 ISO 8601 日期，其余为合法的 strftime 格式。"""
    fmt = (date_format or "").strip()
    if fmt.upper() == "ISO":
        return ISO_DATE_FORMAT
    if "%" not in fmt:
        raise ValueError("日期格式无效：自定义格式需包含 % 占位符，例如 %Y/%m/%d；或输入 ISO。")
    try:
        datetime(2024, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{exc}") from exc
    return fmt


def load_mapping_table(path: str) -> dict[str, str]:
    """加载枚举映射表：第一列为原值，第二列为新值。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 csv / xlsx / xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping: dict[str, str] = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.notna(old) and pd.notna(new):
            mapping[str(old).strip()] = str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def _lookup_key(value) -> str:
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value).strip()


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict[str, str]) -> pd.DataFrame:
    """按映射表替换枚举值，未命中的值保持不变。"""
    require_column(df, column)
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(_lookup_key(v), v) if pd.notna(v) else v
    )
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int | None = None,
                   numeric_format: str = "fixed") -> pd.DataFrame:
    """数值格式化：普通小数（fixed）、百分比（percent）、科学计数法（scientific）。"""
    require_column(df, column)
    if numeric_format not in NUMERIC_FORMATS:
        raise ValueError("数值格式无效。")
    if not is_numeric_column(df[column]):
        raise ValueError(f"字段 {column} 不是数值型字段，无法进行数值格式化。")
    if decimal_places is not None and not (0 <= decimal_places <= 10):
        raise ValueError("小数位数必须在 0 至 10 之间。")
    result = df.copy()
    series = result[column]
    if numeric_format == "fixed":
        result[column] = series.round(decimal_places) if decimal_places is not None else series
        return result
    places = 2 if decimal_places is None else decimal_places
    if numeric_format == "percent":
        result[column] = series.map(lambda v: f"{v * 100:.{places}f}%" if pd.notna(v) else v)
    else:
        result[column] = series.map(lambda v: f"{v:.{places}e}" if pd.notna(v) else v)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "ISO") -> pd.DataFrame:
    """日期标准化：无法解析的值保持原样。"""
    require_column(df, column)
    fmt = validate_date_format(date_format)
    series = df[column]
    if is_numeric_column(series):
        raise ValueError(f"字段 {column} 为数值型，不能进行日期标准化。")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    mask = parsed.notna()
    result = df.copy()
    output = series.astype(object).copy()
    output[mask] = parsed[mask].dt.strftime(fmt)
    result[column] = output
    return result


def _apply_string_mode(value, mode: str):
    if not isinstance(value, str):
        return value
    if mode == "upper":
        return value.upper()
    if mode == "lower":
        return value.lower()
    if mode == "title":
        return value.title()
    if mode == "trim":
        return value.strip()
    if mode == "nospace":
        return re.sub(r"\s+", "", value)
    return _SPECIAL_CHARS.sub("", value)


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    require_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _apply_string_mode(v, mode))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按综合规则批量格式化：数值列、日期列、文本列分别处理。"""
    result = df.copy()
    for column in df.columns:
        series = df[column]
        if pd.api.types.is_bool_dtype(series):
            continue
        if is_numeric_column(series):
            if rule.decimal_places is not None or rule.numeric_format:
                result = format_numeric(result, column, rule.decimal_places,
                                        rule.numeric_format or "fixed")
        elif pd.api.types.is_datetime64_any_dtype(series):
            if rule.date_format:
                result = standardize_dates(result, column, rule.date_format)
        elif rule.string_mode:
            result = process_strings(result, column, rule.string_mode)
    return result
