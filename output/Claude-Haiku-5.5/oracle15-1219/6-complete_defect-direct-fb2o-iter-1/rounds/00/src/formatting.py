"""数据格式操作模块：枚举值替换、数值格式化、日期标准化与字符串处理。"""
import datetime as dt
import os
import re
import warnings

import numpy as np
import pandas as pd

NUMERIC_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "nospace", "filter_special")
DATE_FORMATS = {
    "1": "%Y-%m-%d",
    "2": "%Y/%m/%d",
    "3": "%Y年%m月%d日",
    "4": "%Y%m%d",
}
RULE_LABELS = {
    "decimal": "保留小数位",
    "percent": "百分比",
    "scientific": "科学计数法",
}


def _check_columns(df, columns):
    for col in columns:
        if col not in df.columns:
            raise KeyError(f"字段不存在：{col}")


def load_mapping_file(path):
    """读取枚举映射表（第一列原值，第二列新值），返回 dict。"""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射表文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            table = pd.read_csv(path, dtype=str, encoding="utf-8")
        except UnicodeDecodeError:
            table = pd.read_csv(path, dtype=str, encoding="gbk")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv、.xlsx、.xls 格式")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效记录")
    return mapping


def _map_value(value, mapping):
    if pd.isna(value):
        return value
    return mapping.get(str(value).strip(), value)


def replace_enum_values(df, columns, mapping):
    """按映射表替换指定字段中的枚举值，返回新 DataFrame。"""
    _check_columns(df, columns)
    result = df.copy()
    for col in columns:
        result[col] = result[col].map(lambda v: _map_value(v, mapping))
    return result


def format_numeric(df, columns, mode, decimals=2):
    """数值格式化：decimal（小数位）、percent（百分比字符串）、scientific（科学计数法字符串）。"""
    _check_columns(df, columns)
    if mode not in NUMERIC_MODES:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    if not isinstance(decimals, int) or decimals < 0:
        raise ValueError("小数位数必须为非负整数")
    result = df.copy()
    for col in columns:
        values = pd.to_numeric(result[col], errors="coerce")
        if mode == "decimal":
            result[col] = values.round(decimals)
        elif mode == "percent":
            result[col] = values.map(
                lambda v: np.nan if pd.isna(v) else f"{v * 100:.{decimals}f}%"
            )
        else:
            result[col] = values.map(
                lambda v: np.nan if pd.isna(v) else f"{v:.{decimals}e}"
            )
    return result


def standardize_dates(df, columns, fmt_str):
    """日期标准化：无法解析的值保留原样。"""
    _check_columns(df, columns)
    if not fmt_str:
        raise ValueError("日期格式不能为空")
    result = df.copy()
    for col in columns:
        original = result[col]
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            parsed = pd.to_datetime(original, errors="coerce")
        formatted = parsed.dt.strftime(fmt_str)
        result[col] = formatted.where(parsed.notna(), original)
    return result


def _transform_text(value, mode):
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
    if mode == "filter_special":
        return re.sub(r"[^\w\s]|_", "", value)
    raise ValueError(f"不支持的字符串处理方式：{mode}")


def process_strings(df, columns, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_columns(df, columns)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    result = df.copy()
    for col in columns:
        result[col] = result[col].map(lambda v: _transform_text(v, mode))
    return result


def apply_rules(df, rules):
    """按顺序应用格式化规则列表，返回新的 DataFrame。"""
    result = df
    for rule in rules or []:
        rule_type = rule.get("type")
        columns = [c for c in rule.get("columns", []) if c in result.columns]
        if not columns:
            continue
        if rule_type == "enum":
            result = replace_enum_values(result, columns, rule["mapping"])
        elif rule_type == "numeric":
            result = format_numeric(result, columns, rule["mode"], rule["decimals"])
        elif rule_type == "date":
            result = standardize_dates(result, columns, rule["fmt"])
        elif rule_type == "string":
            result = process_strings(result, columns, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{rule_type}")
    return result


def describe_rule(rule):
    """返回格式化规则的中文描述。"""
    columns = "、".join(str(c) for c in rule.get("columns", []))
    rule_type = rule.get("type")
    if rule_type == "enum":
        return f"枚举替换 | 字段：{columns} | 映射条目：{len(rule.get('mapping', {}))}"
    if rule_type == "numeric":
        label = RULE_LABELS.get(rule.get("mode"), rule.get("mode"))
        return f"数值格式化 | 字段：{columns} | {label} | 小数位：{rule.get('decimals')}"
    if rule_type == "date":
        return f"日期标准化 | 字段：{columns} | 格式：{rule.get('fmt')}"
    if rule_type == "string":
        return f"字符串处理 | 字段：{columns} | 方式：{rule.get('mode')}"
    return f"未知规则 | {rule}"
</parser_error>
