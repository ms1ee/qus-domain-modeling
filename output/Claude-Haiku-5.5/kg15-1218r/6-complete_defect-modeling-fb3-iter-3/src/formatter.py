"""Data formatting: enum mapping, numeric/date/string formatting and rules."""
import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict

import pandas as pd

RULE_TYPES = ("enum", "number", "date", "string")
NUMBER_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip_spaces", "filter_special")

_WHITESPACE = re.compile(r"\s+")
_SPECIAL_CHARS = re.compile(r"[^\w\u4e00-\u9fff]+")


@dataclass
class FormattingRule:
    rule_type: str
    column: str
    decimal_places: int = 2
    number_mode: str = "decimal"
    date_format: str = "%Y-%m-%d"
    string_mode: str = "strip_spaces"
    mapping: Dict[str, str] = field(default_factory=dict)
    mapping_path: str = ""

    def describe(self) -> str:
        if self.rule_type == "enum":
            return f"枚举值替换 字段={self.column} 映射条数={len(self.mapping)} 映射表={self.mapping_path}"
        if self.rule_type == "number":
            return f"数值格式化 字段={self.column} 模式={self.number_mode} 小数位={self.decimal_places}"
        if self.rule_type == "date":
            return f"日期标准化 字段={self.column} 格式={self.date_format}"
        return f"字符串处理 字段={self.column} 模式={self.string_mode}"


def validate_rule(rule: FormattingRule) -> None:
    if rule.rule_type not in RULE_TYPES:
        raise ValueError("未知的格式化规则类型。")
    if rule.rule_type == "enum" and not rule.mapping:
        raise ValueError("映射表为空，无法执行枚举值替换。")
    if rule.rule_type == "number":
        if rule.number_mode not in NUMBER_MODES:
            raise ValueError("未知的数值格式模式。")
        if not 0 <= rule.decimal_places <= 10:
            raise ValueError("小数位数必须在 0 到 10 之间。")
    if rule.rule_type == "date":
        try:
            datetime(2000, 1, 1).strftime(rule.date_format)
        except (ValueError, TypeError) as exc:
            raise ValueError(f"日期格式无效：{rule.date_format}") from exc
    if rule.rule_type == "string" and rule.string_mode not in STRING_MODES:
        raise ValueError("未知的字符串处理模式。")


def load_mapping_table(path: str) -> Dict[str, str]:
    """Load a key-value mapping table (no header; first column original, second column new)."""
    path = (path or "").strip()
    if not os.path.isfile(path):
        raise ValueError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            table = pd.read_csv(path, header=None, dtype=str, encoding="utf-8-sig")
        elif ext in (".xlsx", ".xls"):
            table = pd.read_excel(path, header=None, dtype=str)
        else:
            raise ValueError("映射表仅支持 .csv、.xlsx 或 .xls 格式。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"读取映射表失败：{exc}") from exc
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    table = table.iloc[:, :2].dropna()
    mapping = {str(old).strip(): str(new).strip() for old, new in zip(table.iloc[:, 0], table.iloc[:, 1])}
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def _map_value(value, mapping: Dict[str, str]):
    if pd.isna(value):
        return value
    return mapping.get(str(value).strip(), value)


def _format_number(series: pd.Series, decimal_places: int, mode: str) -> pd.Series:
    numeric = pd.to_numeric(series, errors="coerce")
    if mode == "decimal":
        return numeric.round(decimal_places)

    def convert(x):
        if pd.isna(x):
            return x
        if mode == "percent":
            return f"{x * 100:.{decimal_places}f}%"
        return f"{x:.{decimal_places}e}"

    return numeric.map(convert)


def _format_date(series: pd.Series, date_format: str) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(date_format)
    return formatted.where(parsed.notna(), series)


def _format_string(series: pd.Series, mode: str) -> pd.Series:
    def convert(value):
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
            return _WHITESPACE.sub("", text)
        return _SPECIAL_CHARS.sub("", text)

    return series.map(convert)


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """Apply one formatting rule and return a new DataFrame."""
    validate_rule(rule)
    if rule.column not in df.columns:
        raise ValueError(f"字段不存在：{rule.column}")
    result = df.copy()
    series = result[rule.column]
    if rule.rule_type == "enum":
        result[rule.column] = series.map(lambda v: _map_value(v, rule.mapping))
    elif rule.rule_type == "number":
        result[rule.column] = _format_number(series, rule.decimal_places, rule.number_mode)
    elif rule.rule_type == "date":
        result[rule.column] = _format_date(series, rule.date_format)
    else:
        result[rule.column] = _format_string(series, rule.string_mode)
    return result


def apply_formatting(df: pd.DataFrame, rules) -> pd.DataFrame:
    """Apply a list of formatting rules in order."""
    result = df
    for rule in rules or []:
        result = apply_formatting_rule(result, rule)
    return result
