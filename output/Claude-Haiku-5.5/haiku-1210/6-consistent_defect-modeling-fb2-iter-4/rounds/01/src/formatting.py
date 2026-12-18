"""Data formatting: enumerated value mapping, numeric formatting, ISO dates and string processing."""

import re
import warnings
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import pandas as pd

from . import analysis, data_loader

NUMERIC_FORMATS = ("decimal", "percent", "scientific")
STRING_CASE_MODES = ("none", "upper", "lower", "title")
ISO_DATE_FORMATS = ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S")


def _require(df: pd.DataFrame, column: str) -> pd.Series:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    return df[column]


def apply_value_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """Replace enumerated values according to a source=target mapping."""
    _require(df, column)
    if not mapping:
        raise ValueError("映射规则不能为空。")
    str_map = {str(k): str(v) for k, v in mapping.items()}

    def _replace(value):
        if pd.isna(value):
            return value
        keys = [str(value)]
        if isinstance(value, float) and value.is_integer():
            keys.append(str(int(value)))
        for key in keys:
            if key in str_map:
                return str_map[key]
        return value

    result = df.copy()
    result[column] = result[column].map(_replace)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   numeric_format: str = "decimal") -> pd.DataFrame:
    """Format a numerical field as decimal-rounded numbers, percentages or scientific notation."""
    if numeric_format not in NUMERIC_FORMATS:
        raise ValueError("不支持的数值格式类型。")
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须在 0 到 10 之间。")
    series = analysis.coerce_numeric_series(_require(df, column))
    if series is None:
        raise ValueError(f"字段 {column} 不是数值字段，无法格式化。")
    result = df.copy()
    if numeric_format == "decimal":
        result[column] = series.round(decimal_places)
    elif numeric_format == "percent":
        result[column] = series.map(
            lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else x)
    else:
        result[column] = series.map(
            lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else x)
    return result


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = "%Y-%m-%d") -> pd.DataFrame:
    """Standardize a date field to ISO 8601 (date or date-time). Unparseable values are kept."""
    if date_format not in ISO_DATE_FORMATS:
        raise ValueError("仅支持 ISO 8601 日期格式。")
    series = _require(df, column)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    if parsed.notna().sum() == 0 and series.notna().sum() > 0:
        raise ValueError(f"字段 {column} 中没有可识别的日期值。")
    formatted = parsed.dt.strftime(date_format)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def process_strings(df: pd.DataFrame, column: str, case_mode: str = "none",
                    remove_spaces: bool = False, filter_special: bool = False) -> pd.DataFrame:
    """Case conversion, space removal and special character filtering for a text field."""
    if case_mode not in STRING_CASE_MODES:
        raise ValueError("不支持的大小写转换方式。")
    _require(df, column)

    def _process(value):
        if pd.isna(value):
            return value
        text = str(value)
        if filter_special:
            text = re.sub(r"[^\w\s]", "", text)
        if remove_spaces:
            text = re.sub(r"\s+", "", text)
        if case_mode == "upper":
            text = text.upper()
        elif case_mode == "lower":
            text = text.lower()
        elif case_mode == "title":
            text = text.title()
        return text

    result = df.copy()
    result[column] = result[column].map(_process)
    return result


@dataclass
class FormattingRule:
    """Formatting rule applied to a worksheet (used for export or in-place formatting)."""
    decimal_places: int = 2
    numeric_format: Optional[str] = None
    date_format: Optional[str] = None
    string_case: str = "none"
    remove_spaces: bool = False
    filter_special: bool = False
    value_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def describe(self) -> str:
        parts: List[str] = []
        if self.numeric_format:
            parts.append(f"数值格式={self.numeric_format}, 小数位={self.decimal_places}")
        if self.date_format:
            parts.append(f"日期格式={self.date_format}")
        if self.string_case != "none" or self.remove_spaces or self.filter_special:
            parts.append(f"字符串处理(大小写={self.string_case}, 去空格={self.remove_spaces}, "
                         f"过滤特殊字符={self.filter_special})")
        for column, mapping in self.value_mappings.items():
            parts.append(f"映射[{column}]={len(mapping)}项")
        return "; ".join(parts) if parts else "无格式规则"


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a formatting rule to all applicable columns and return a new DataFrame."""
    result = df.copy()
    for column, mapping in rule.value_mappings.items():
        if column in result.columns and mapping:
            result = apply_value_mapping(result, column, mapping)
    if rule.date_format:
        for column in list(result.columns):
            if data_loader.infer_field_type(result[column]) == "date":
                result = standardize_dates(result, column, rule.date_format)
    if rule.numeric_format:
        for column in list(result.columns):
            if analysis.coerce_numeric_series(result[column]) is not None:
                result = format_numeric(result, column, rule.decimal_places, rule.numeric_format)
    if rule.string_case != "none" or rule.remove_spaces or rule.filter_special:
        for column in list(result.columns):
            if pd.api.types.is_object_dtype(result[column]) and \
                    data_loader.infer_field_type(result[column]) == "text":
                result = process_strings(result, column, rule.string_case,
                                         rule.remove_spaces, rule.filter_special)
    return result
