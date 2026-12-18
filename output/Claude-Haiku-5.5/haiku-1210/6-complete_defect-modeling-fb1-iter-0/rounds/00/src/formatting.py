"""数据格式化模块：枚举值替换、数值格式化、日期标准化与字符串处理。"""

from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass

import pandas as pd

NUMBER_FORMATS = ("decimal", "percent", "scientific")
STRING_MODES = ("none", "upper", "lower", "title", "strip_spaces", "filter_special")

_SPECIAL_CHARS = re.compile(r"[^\w\s]|_")
_ALL_SPACES = re.compile(r"\s+")


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_processing_mode: str = "none"
    mapping_table: dict | None = None

    def validate(self) -> None:
        if not isinstance(self.decimal_places, int) or not 0 <= self.decimal_places <= 10:
            raise ValueError("小数位数必须为 0 到 10 之间的整数。")
        if self.number_format not in NUMBER_FORMATS:
            raise ValueError("数值格式仅支持 decimal / percent / scientific。")
        if not self.date_format:
            raise ValueError("日期格式不能为空。")
        if self.string_processing_mode not in STRING_MODES:
            raise ValueError("不支持的字符串处理方式。")


def load_mapping_table(file_path: str) -> dict:
    """读取映射表：第一列为原值，第二列为替换值，首行为表头。"""
    if not isinstance(file_path, str) or not file_path.strip():
        raise ValueError("映射表路径不能为空。")
    path = file_path.strip().strip('"').strip("'")
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            df = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            df = pd.read_excel(path, dtype=str)
        else:
            raise ValueError("映射表仅支持 .xlsx / .xls / .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）。")
    mapping = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def apply_mapping(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """枚举值替换：未在映射表中的值保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not mapping:
        raise ValueError("映射表为空。")
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_replace)
    return result


def _validate_number_args(decimal_places: int, number_format: str) -> None:
    if not isinstance(decimal_places, int) or not 0 <= decimal_places <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式仅支持 decimal / percent / scientific。")


def _format_number(value, decimal_places: int, number_format: str):
    if pd.isna(value):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if number_format == "percent":
        return f"{number * 100:.{decimal_places}f}%"
    if number_format == "scientific":
        return f"{number:.{decimal_places}e}"
    return f"{number:.{decimal_places}f}"


def format_numeric_columns(df: pd.DataFrame, columns, decimal_places: int = 2,
                           number_format: str = "decimal") -> pd.DataFrame:
    """数值格式化：普通小数 / 百分比 / 科学计数法，输出为格式化后的文本。"""
    _validate_number_args(decimal_places, number_format)
    result = df.copy()
    for col in columns:
        if col not in result.columns:
            raise ValueError(f"字段不存在：{col}")
        result[col] = result[col].map(lambda v: _format_number(v, decimal_places, number_format))
    return result


def _standardize_series(series: pd.Series, date_format: str) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    fallback = series.map(lambda v: v if pd.isna(v) else str(v))
    return formatted.where(parsed.notna(), fallback)


def standardize_date_columns(df: pd.DataFrame, columns, date_format: str) -> pd.DataFrame:
    """日期标准化：统一输出为指定格式，无法解析的值保留原文。"""
    if not date_format:
        raise ValueError("日期格式不能为空。")
    result = df.copy()
    for col in columns:
        if col not in result.columns:
            raise ValueError(f"字段不存在：{col}")
        result[col] = _standardize_series(result[col], date_format)
    return result


def _process_text(value, mode: str):
    if pd.isna(value):
        return value
    text = str(value)
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "strip_spaces":
        return _ALL_SPACES.sub("", text)
    if mode == "filter_special":
        return _SPECIAL_CHARS.sub("", text)
    return text


def process_string_columns(df: pd.DataFrame, columns, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    if mode not in STRING_MODES:
        raise ValueError("不支持的字符串处理方式。")
    result = df.copy()
    if mode == "none":
        return result
    for col in columns:
        if col not in result.columns:
            raise ValueError(f"字段不存在：{col}")
        result[col] = result[col].map(lambda v: _process_text(v, mode))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule, numeric_columns=(),
                          date_columns=(), string_columns=()) -> pd.DataFrame:
    """按格式规则依次应用：枚举替换 → 数值格式化 → 日期标准化 → 字符串处理。"""
    rule.validate()
    result = df.copy()
    numeric = [c for c in numeric_columns if c in result.columns]
    dates = [c for c in date_columns if c in result.columns]
    strings = [c for c in string_columns if c in result.columns]
    if rule.mapping_table:
        for col in strings:
            result = apply_mapping(result, col, rule.mapping_table)
    if numeric:
        result = format_numeric_columns(result, numeric, rule.decimal_places, rule.number_format)
    if dates:
        result = standardize_date_columns(result, dates, rule.date_format)
    if strings and rule.string_processing_mode != "none":
        result = process_string_columns(result, strings, rule.string_processing_mode)
    return result
