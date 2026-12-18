"""数据格式化模块：枚举替换、数值格式化、日期标准化与字符串处理。"""

import re
import warnings

import pandas as pd

DATE_FORMATS = {
    "date": "%Y-%m-%d",
    "datetime": "%Y-%m-%dT%H:%M:%S",
}
NUMERIC_MODES = ("decimal", "percent", "scientific")
_SPECIAL_CHARS = re.compile(r"[^\w\s\u4e00-\u9fff]")


def key_text(value):
    """将单元格值规范化为文本（如 1.0 视为 '1'）。"""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def parse_mapping(text):
    """解析用户输入的映射规则，格式为 原值=新值，多组用英文逗号分隔。"""
    mapping = {}
    for part in re.split(r"[,，]", text or ""):
        part = part.strip()
        if not part:
            continue
        if "=" not in part:
            raise ValueError(f"映射格式错误：'{part}'，应为 原值=新值")
        key, value = part.split("=", 1)
        key = key.strip()
        if not key:
            raise ValueError("映射的原值不能为空")
        mapping[key] = value.strip()
    if not mapping:
        raise ValueError("映射规则不能为空")
    return mapping


def replace_enum_values(df, column, mapping):
    """按映射替换枚举字段的值，返回新 DataFrame。"""
    _check_column(df, column)
    if not mapping:
        raise ValueError("映射规则不能为空")
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(key_text(value), value)

    result[column] = df[column].map(_replace)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：保留小数位、百分比或科学计数法。"""
    _check_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式类型无效")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数")
    result = df.copy()
    numbers = pd.to_numeric(df[column], errors="coerce")
    if mode == "decimal":
        result[column] = numbers.round(decimals)
    elif mode == "percent":
        result[column] = numbers.mul(100).round(decimals).map(
            lambda x: None if pd.isna(x) else f"{x:.{decimals}f}%")
    else:
        result[column] = numbers.map(
            lambda x: None if pd.isna(x) else f"{x:.{decimals}e}")
    return result


def format_date(df, column, fmt="date"):
    """将日期字段统一为 ISO 8601 格式（YYYY-MM-DD 或 YYYY-MM-DDTHH:MM:SS）。"""
    _check_column(df, column)
    if fmt not in DATE_FORMATS:
        raise ValueError("日期格式无效，可选：date、datetime")
    result = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    formatted = parsed.dt.strftime(DATE_FORMATS[fmt])
    result[column] = formatted.where(parsed.notna(), None)
    return result


_STRING_OPERATIONS = {
    "upper": lambda s: s.upper(),
    "lower": lambda s: s.lower(),
    "title": lambda s: s.title(),
    "trim": lambda s: s.strip(),
    "remove_spaces": lambda s: re.sub(r"\s+", "", s),
    "filter_special": lambda s: _SPECIAL_CHARS.sub("", s),
}


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in _STRING_OPERATIONS:
        raise ValueError("字符串处理方式无效")
    operation = _STRING_OPERATIONS[mode]
    result = df.copy()
    result[column] = df[column].map(
        lambda v: v if pd.isna(v) else operation(str(v)))
    return result


def apply_format_rules(df, rules):
    """依次应用已配置的格式规则。

    rules 结构：
        {"enum": {列名: {原值: 新值}},
         "numeric": {列名: {"decimals": int, "mode": str}},
         "date": {列名: "date"|"datetime"},
         "string": {列名: 处理方式}}
    """
    result = df.copy()
    for column, mapping in rules.get("enum", {}).items():
        if column in result.columns:
            result = replace_enum_values(result, column, mapping)
    for column, cfg in rules.get("numeric", {}).items():
        if column in result.columns:
            result = format_numeric(result, column, cfg.get("decimals", 2), cfg.get("mode", "decimal"))
    for column, fmt in rules.get("date", {}).items():
        if column in result.columns:
            result = format_date(result, column, fmt)
    for column, mode in rules.get("string", {}).items():
        if column in result.columns:
            result = process_strings(result, column, mode)
    return result
