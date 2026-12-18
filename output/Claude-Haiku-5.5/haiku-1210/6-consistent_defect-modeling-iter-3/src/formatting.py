"""数据格式化模块：枚举值替换、数值格式化、日期标准化、字符串处理与格式化规则。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, Dict, Optional

import numpy as np
import pandas as pd

import data_import as di

NUMBER_FORMATS: Dict[str, str] = {
    "decimal": "小数（保留指定位数）",
    "percent": "百分比",
    "scientific": "科学计数法",
}
STRING_PROCESSING_MODES: Dict[str, str] = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "remove_spaces": "去除空格",
    "filter_special": "过滤特殊字符",
}
DATE_FORMATS: Dict[str, str] = {
    "date": "%Y-%m-%d",
    "datetime": "%Y-%m-%dT%H:%M:%S",
}
DATE_FORMAT_LABELS: Dict[str, str] = {
    "date": "YYYY-MM-DD（ISO 8601 日期）",
    "datetime": "YYYY-MM-DDTHH:MM:SS（ISO 8601 日期时间）",
}

_STRING_FUNCS: Dict[str, Callable[[str], str]] = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
}


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "date"
    string_processing_mode: Optional[str] = None
    enum_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)


def _require_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise ValueError(f"字段 '{column}' 不存在。")


def _require_numeric(df: pd.DataFrame, column: str) -> None:
    _require_column(df, column)
    series = df[column]
    if not pd.api.types.is_numeric_dtype(series) or pd.api.types.is_bool_dtype(series):
        raise ValueError(f"字段 '{column}' 不是数值字段。")


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """按 key=value 映射替换枚举值，未出现在映射中的值保持不变。"""
    _require_column(df, column)
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int,
                   number_format: str) -> pd.DataFrame:
    """数值格式化：小数位、百分比或科学计数法。"""
    _require_numeric(df, column)
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式必须为 decimal、percent 或 scientific。")
    result = df.copy()
    numbers = pd.to_numeric(result[column], errors="coerce")
    if number_format == "decimal":
        result[column] = numbers.round(decimal_places)
    elif number_format == "percent":
        result[column] = numbers.map(
            lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimal_places}f}%"
        )
    else:
        result[column] = numbers.map(
            lambda v: np.nan if pd.isna(v) else f"{v:.{decimal_places}e}"
        )
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "date") -> pd.DataFrame:
    """将日期字段标准化为 ISO 8601 格式；无法解析的值保持原样。"""
    _require_column(df, column)
    if date_format not in DATE_FORMATS:
        raise ValueError("日期格式必须为 date 或 datetime。")
    original = df[column]
    parsed = pd.to_datetime(original, errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[date_format])
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), original)
    return result


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _require_column(df, column)
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理模式不合法。")
    func = _STRING_FUNCS[mode]
    result = df.copy()
    result[column] = result[column].map(lambda v: func(v) if isinstance(v, str) else v)
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理整个数据表（返回副本，不修改原数据）。"""
    result = df.copy()
    for column, mapping in rule.enum_mappings.items():
        if column in result.columns and mapping:
            result = replace_enum_values(result, column, mapping)
    for column in list(result.columns):
        series = result[column]
        if pd.api.types.is_bool_dtype(series):
            continue
        if pd.api.types.is_numeric_dtype(series):
            result = format_numeric(result, column, rule.decimal_places, rule.number_format)
        elif di.infer_data_type(series) == di.DATA_TYPE_DATE:
            result = standardize_dates(result, column, rule.date_format)
        elif rule.string_processing_mode and di.infer_data_type(series) == di.DATA_TYPE_TEXT:
            result = process_strings(result, column, rule.string_processing_mode)
    return result
