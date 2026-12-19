"""数据格式操作之格式化模块：枚举值替换、数值/日期/字符串格式化与格式化规则。"""

import re
from dataclasses import dataclass, field
from typing import Dict

import pandas as pd

from .data_import import classify_field

NUMBER_FORMATS = {"decimal": "小数", "percent": "百分比", "scientific": "科学计数法"}
DATE_FORMATS = {"date": "日期 YYYY-MM-DD", "datetime": "日期时间 YYYY-MM-DDTHH:MM:SS"}
ISO_PATTERNS = {"date": "%Y-%m-%d", "datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODES = {
    "none": "不处理",
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip_spaces": "去除空格",
    "filter_special": "过滤特殊字符",
}


def value_key(value) -> str:
    """将单元格值转换为用于映射匹配的文本键（1.0 与 1 视为相同）。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


@dataclass
class FormattingRule:
    decimal_places: int = 2
    number_format: str = "decimal"
    date_format: str = "date"
    string_processing_mode: str = "none"
    value_mappings: Dict[str, Dict[str, str]] = field(default_factory=dict)

    def describe(self) -> str:
        mappings = ", ".join(
            f"{col}({len(m)}项)" for col, m in self.value_mappings.items() if m
        ) or "无"
        return (f"小数位数: {self.decimal_places}; 数值格式: {NUMBER_FORMATS[self.number_format]}; "
                f"日期格式: {DATE_FORMATS[self.date_format]}; "
                f"字符串处理: {STRING_MODES[self.string_processing_mode]}; 枚举映射: {mappings}")


def parse_mapping_text(text: str) -> Dict[str, str]:
    """解析交互输入的映射关系，格式为 key=value，多组之间用逗号或分号分隔。"""
    mapping: Dict[str, str] = {}
    for item in re.split(r"[,，;；\n]", text):
        item = item.strip()
        if not item:
            continue
        if "=" not in item:
            raise ValueError(f"映射格式错误：'{item}'，应为 key=value 形式。")
        key, value = item.split("=", 1)
        key, value = key.strip(), value.strip()
        if not key:
            raise ValueError(f"映射格式错误：'{item}' 的原值不能为空。")
        mapping[key] = value
    if not mapping:
        raise ValueError("未输入有效的映射关系。")
    return mapping


def apply_value_mapping(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    """枚举值替换：未在映射中出现的值保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if not mapping:
        raise ValueError("映射规则为空。")
    result = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        return mapping.get(value_key(value), value)

    result[column] = result[column].map(_map)
    return result


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int, number_format: str) -> pd.DataFrame:
    """数值格式化：小数（保留位数）、百分比或科学计数法。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式仅支持 decimal、percent 或 scientific。")
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数应在 0 到 10 之间。")
    result = df.copy()
    values = pd.to_numeric(result[column], errors="coerce")
    if number_format == "decimal":
        result[column] = values.round(decimal_places)
        return result

    def _fmt(value):
        if pd.isna(value):
            return None
        if number_format == "percent":
            return f"{value * 100:.{decimal_places}f}%"
        return f"{value:.{decimal_places}e}"

    result[column] = values.map(_fmt)
    return result


def format_date(df: pd.DataFrame, column: str, date_kind: str) -> pd.DataFrame:
    """日期标准化，仅输出 ISO 8601 格式（date 或 datetime）。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if date_kind not in ISO_PATTERNS:
        raise ValueError("日期格式仅支持 ISO 8601 标准的 date 或 datetime 两种。")
    result = df.copy()
    pattern = ISO_PATTERNS[date_kind]
    parsed = pd.to_datetime(result[column], errors="coerce")
    result[column] = parsed.map(lambda t: None if pd.isna(t) else t.strftime(pattern))
    return result


def process_string(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式无效。")
    result = df.copy()
    if mode == "none":
        return result
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "strip_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^\w\s]", "", s),
    }
    func = funcs[mode]
    result[column] = result[column].map(lambda v: v if pd.isna(v) else func(str(v)))
    return result


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule) -> pd.DataFrame:
    """按格式化规则处理整个数据表（导出时使用）。"""
    types = {col: classify_field(df[col])["dataType"] for col in df.columns}
    result = df.copy()
    for column, mapping in rule.value_mappings.items():
        if mapping and column in result.columns:
            result = apply_value_mapping(result, column, mapping)
    for column in df.columns:
        data_type = types[column]
        has_mapping = bool(rule.value_mappings.get(column))
        if data_type == "numerical":
            if has_mapping or not pd.api.types.is_numeric_dtype(result[column]):
                continue
            result = format_numeric(result, column, rule.decimal_places, rule.number_format)
        elif data_type == "date" and not has_mapping:
            result = format_date(result, column, rule.date_format)
        elif data_type == "text" and rule.string_processing_mode != "none":
            result = process_string(result, column, rule.string_processing_mode)
    return result
