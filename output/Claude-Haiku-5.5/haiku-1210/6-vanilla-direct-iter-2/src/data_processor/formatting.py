"""数据格式化模块：枚举替换、数值格式化、日期标准化、字符串处理。"""

import os
import re
import warnings

import pandas as pd

STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
NUMERIC_MODES = ("decimal", "percent", "scientific")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def load_mapping_file(path):
    """读取枚举映射表：第一列为原值，第二列为新值。返回 {原值: 新值}。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 csv、xlsx、xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射表中没有有效的映射规则。")
    return mapping


def replace_enum(df, column, mapping):
    """按映射表替换枚举值，未在映射表中的值保持不变。"""
    _check_column(df, column)
    normalized = {str(k): v for k, v in mapping.items()}
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        return normalized.get(str(value), value)

    result[column] = result[column].map(convert)
    return result


def format_numeric(df, column, decimals=2, mode="decimal"):
    """数值格式化：小数位、百分比或科学计数法。"""
    _check_column(df, column)
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式仅支持 decimal、percent、scientific。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 15:
        raise ValueError("小数位数必须为 0 到 15 之间的整数。")
    result = df.copy()
    numeric = pd.to_numeric(result[column], errors="coerce")
    if mode == "decimal":
        result[column] = numeric.round(decimals)
    elif mode == "percent":
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v * 100:.{decimals}f}%"
        )
    else:
        result[column] = numeric.map(
            lambda v: None if pd.isna(v) else f"{v:.{decimals}e}"
        )
    return result


def _parse_dates(series):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return pd.to_datetime(series, errors="coerce", format="mixed")
        except (TypeError, ValueError):
            return pd.to_datetime(series, errors="coerce")


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    """日期标准化：解析后按指定格式输出（默认 ISO 8601）。无法解析的值为空。"""
    _check_column(df, column)
    if not fmt:
        raise ValueError("日期格式不能为空。")
    result = df.copy()
    parsed = _parse_dates(result[column])
    result[column] = parsed.dt.strftime(fmt)
    return result


def process_strings(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理方式不支持。")
    operations = {
        "upper": lambda s: s.upper(),
        "lower": lambda s: s.lower(),
        "title": lambda s: s.title(),
        "strip": lambda s: s.strip(),
        "remove_spaces": lambda s: re.sub(r"\s+", "", s),
        "filter_special": lambda s: re.sub(r"[^\w\u4e00-\u9fff\s]", "", s),
    }
    func = operations[mode]
    result = df.copy()

    def convert(value):
        if pd.isna(value):
            return value
        return func(str(value))

    result[column] = result[column].map(convert)
    return result


def apply_format_rules(df, rules):
    """依次应用格式规则列表。

    规则格式：{"type": "enum"|"numeric"|"date"|"string", "column": 字段名, "params": {...}}
    """
    result = df
    for rule in rules:
        rule_type = rule["type"]
        column = rule["column"]
        params = rule.get("params", {})
        if column not in result.columns:
            continue
        if rule_type == "enum":
            result = replace_enum(result, column, params["mapping"])
        elif rule_type == "numeric":
            result = format_numeric(
                result,
                column,
                decimals=params.get("decimals", 2),
                mode=params.get("mode", "decimal"),
            )
        elif rule_type == "date":
            result = standardize_dates(result, column, fmt=params.get("fmt", "%Y-%m-%d"))
        elif rule_type == "string":
            result = process_strings(result, column, params.get("mode", "strip"))
        else:
            raise ValueError(f"未知的格式规则类型：{rule_type}")
    return result
