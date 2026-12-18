"""数据格式化：枚举值映射替换、数值格式化、日期标准化、字符串处理。"""
from __future__ import annotations

import os
import re
import warnings
from typing import Callable, Dict, Optional

import pandas as pd

from src.importer import DATE, infer_data_type
from src.models import FormattingRule

STRING_MODES: Dict[str, str] = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "remove_special": "过滤特殊字符",
}
ISO_DATE_FORMAT = "%Y-%m-%d"
DEFAULT_DECIMAL_PLACES = 2


def _read_csv_any(path: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别映射表的文件编码，请使用 UTF-8 或 GBK 编码。")


def load_mapping_table(path: str) -> Dict[str, str]:
    """读取映射表：第一行为表头，前两列分别为"原值"与"替换值"。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    elif ext == ".csv":
        df = _read_csv_any(path)
    else:
        raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、替换值）。")
    mapping: Dict[str, str] = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def apply_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：未在映射表中的值保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    result = df.copy()

    def _lookup(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_lookup)
    return result


def format_numeric(series: pd.Series, decimal_places: int = DEFAULT_DECIMAL_PLACES,
                   percentage: bool = False, scientific: bool = False) -> pd.Series:
    """数值格式化：固定小数位、百分比或科学计数法，输出文本形式。"""
    digits = DEFAULT_DECIMAL_PLACES if decimal_places is None else decimal_places

    def _fmt(value):
        if pd.isna(value):
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return value
        if scientific:
            return f"{number:.{digits}e}"
        if percentage:
            return f"{number * 100:.{digits}f}%"
        return f"{number:.{digits}f}"

    return series.map(_fmt)


def standardize_dates(series: pd.Series, date_format: Optional[str] = None) -> pd.Series:
    """日期标准化。date_format 为 None/ISO 时使用 ISO 8601 (YYYY-MM-DD)，否则使用自定义 strftime 格式。"""
    if date_format in (None, "", "ISO", "iso"):
        fmt = ISO_DATE_FORMAT
    else:
        fmt = date_format
        try:
            from datetime import datetime
            datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
        except ValueError as exc:
            raise ValueError(f"日期格式无效：{exc}") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    return formatted.where(parsed.notna(), series)


def _string_functions() -> Dict[str, Callable[[str], str]]:
    return {
        "upper": lambda t: t.upper(),
        "lower": lambda t: t.lower(),
        "title": lambda t: t.title(),
        "strip": lambda t: t.strip(),
        "remove_spaces": lambda t: re.sub(r"\s+", "", t),
        "remove_special": lambda t: re.sub(r"[^\w\s]", "", t),
    }


def string_process(series: pd.Series, mode: str) -> pd.Series:
    """字符串处理：大小写转换、去空格、过滤特殊字符。"""
    functions = _string_functions()
    if mode not in functions:
        raise ValueError("字符串处理方式无效。")
    func = functions[mode]
    return series.map(lambda v: v if pd.isna(v) else func(str(v)))


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理整张表（导出时使用）。"""
    result = df.copy()
    numeric_requested = (rule.decimal_places is not None or rule.percentage_format
                         or rule.scientific_notation)
    for col in result.columns:
        series = result[col]
        if pd.api.types.is_bool_dtype(series):
            continue
        if pd.api.types.is_numeric_dtype(series):
            if numeric_requested:
                digits = DEFAULT_DECIMAL_PLACES if rule.decimal_places is None else rule.decimal_places
                result[col] = format_numeric(series, digits,
                                             rule.percentage_format, rule.scientific_notation)
            continue
        if rule.date_format and infer_data_type(series) == DATE:
            result[col] = standardize_dates(series, rule.date_format)
            continue
        if rule.string_processing_mode:
            result[col] = string_process(series, rule.string_processing_mode)
    return result
