"""Data formatting: enumerated value mapping, numeric/date/string formatting."""
from __future__ import annotations

import os
import re
import warnings
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

import pandas as pd

from utils import is_numeric_series

ISO_DATE_FORMAT = "%Y-%m-%d"


@dataclass
class FormattingRule:
    mapping_file_path: Optional[str] = None
    decimal_places: Optional[int] = None
    number_format: Optional[str] = None        # None | 'percent' | 'scientific'
    date_format: Optional[str] = None          # None | 'ISO' | custom pattern
    string_processing_mode: Optional[str] = None
    date_columns: List = field(default_factory=list)
    target_columns: List = field(default_factory=list)  # empty = all text columns


def load_mapping_table(file_path: str) -> Dict[str, str]:
    """Load key-value mapping. First column: original value, second: replacement. First row is header."""
    if not os.path.isfile(file_path):
        raise ValueError(f"映射表文件不存在: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext in (".xlsx", ".xls"):
            table = pd.read_excel(file_path, dtype=str)
        elif ext == ".csv":
            table = pd.read_csv(file_path, dtype=str, encoding="utf-8-sig")
        else:
            raise ValueError("映射表仅支持 .xlsx、.xls 或 .csv 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败: {exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、替换值。")
    mapping: Dict[str, str] = {}
    for raw, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(raw):
            continue
        mapping[str(raw).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效条目。")
    return mapping


def replace_enumerated(series: pd.Series, mapping: Dict[str, str]) -> pd.Series:
    def repl(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)
    return series.map(repl)


def format_numbers(series: pd.Series, decimal_places: Optional[int] = None,
                   number_format: Optional[str] = None) -> pd.Series:
    if number_format == "percent":
        places = 2 if decimal_places is None else decimal_places
        return series.map(lambda v: None if pd.isna(v) else f"{v * 100:.{places}f}%")
    if number_format == "scientific":
        places = 2 if decimal_places is None else decimal_places
        return series.map(lambda v: None if pd.isna(v) else f"{v:.{places}e}")
    if decimal_places is not None:
        return series.round(decimal_places)
    return series


def _to_strftime_pattern(pattern: str) -> str:
    for token, code in (("YYYY", "%Y"), ("MM", "%m"), ("DD", "%d"),
                        ("HH", "%H"), ("mm", "%M"), ("ss", "%S")):
        pattern = pattern.replace(token, code)
    return pattern


def format_dates(series: pd.Series, date_format: str) -> pd.Series:
    if date_format.upper() == "ISO":
        pattern = ISO_DATE_FORMAT
    else:
        pattern = _to_strftime_pattern(date_format)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    return parsed.dt.strftime(pattern)


_STRING_FUNCS: Dict[str, Callable[[str], str]] = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: re.sub(r"[^\w\u4e00-\u9fff]", "", s),
}


def process_strings(series: pd.Series, mode: str) -> pd.Series:
    if mode not in _STRING_FUNCS:
        raise ValueError("字符串处理方式无效。")
    func = _STRING_FUNCS[mode]
    return series.map(lambda v: v if pd.isna(v) else func(str(v)))


def apply_formatting(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply a formatting rule to a copy of df."""
    result = df.copy()
    mapping = load_mapping_table(rule.mapping_file_path) if rule.mapping_file_path else None
    for col in result.columns:
        series = result[col]
        is_date_col = pd.api.types.is_datetime64_any_dtype(series) or col in rule.date_columns
        if is_date_col:
            if rule.date_format:
                result[col] = format_dates(series, rule.date_format)
            continue
        if is_numeric_series(series):
            if rule.decimal_places is not None or rule.number_format:
                result[col] = format_numbers(series, rule.decimal_places, rule.number_format)
            continue
        if rule.target_columns and col not in rule.target_columns:
            continue
        if mapping:
            result[col] = replace_enumerated(series, mapping)
        if rule.string_processing_mode:
            result[col] = process_strings(result[col], rule.string_processing_mode)
    return result
