"""Enumerated value replacement, numeric/date/string formatting and format rule handling."""

import datetime
import os
import re
import warnings

import pandas as pd
from pandas.api.types import is_bool_dtype, is_numeric_dtype

NUMERIC_MODE_LABELS = {"decimal": "小数位数", "percent": "百分比", "scientific": "科学计数法"}
DATE_FORMATS = {"iso_date": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}
STRING_MODE_LABELS = {
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "strip_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _read_csv_any_encoding(path):
    last_error = None
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
    raise ValueError(f"无法识别映射文件编码：{last_error}")


def load_mapping_file(path):
    """Read a mapping table (first row = header, column 1 = original value, column 2 = new value)."""
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    lower = path.lower()
    if lower.endswith(".csv"):
        table = _read_csv_any_encoding(path)
    elif lower.endswith((".xlsx", ".xls")):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 CSV 或 Excel 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射表中没有有效的映射关系。")
    return mapping


def replace_enum_values(df, column, mapping):
    _check_column(df, column)
    out = df.copy()
    out[column] = out[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return out


def format_numeric(df, column, mode="decimal", decimals=2):
    _check_column(df, column)
    series = df[column]
    if not is_numeric_dtype(series) or is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段，无法格式化。")
    if not isinstance(decimals, int) or decimals < 0 or decimals > 10:
        raise ValueError("小数位数必须为 0-10 之间的整数。")
    out = df.copy()
    if mode == "decimal":
        out[column] = series.round(decimals)
    elif mode == "percent":
        out[column] = series.map(lambda v: f"{v * 100:.{decimals}f}%" if pd.notna(v) else v)
    elif mode == "scientific":
        out[column] = series.map(lambda v: f"{v:.{decimals}e}" if pd.notna(v) else v)
    else:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    return out


def standardize_dates(df, column, fmt="%Y-%m-%d"):
    _check_column(df, column)
    if not fmt:
        raise ValueError("日期格式不能为空。")
    try:
        datetime.datetime(2000, 1, 1, 12, 0, 0).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(df[column], errors="coerce")
    out = df.copy()
    out[column] = parsed.dt.strftime(fmt)
    return out


def process_strings(df, column, mode):
    _check_column(df, column)
    funcs = {
        "upper": str.upper,
        "lower": str.lower,
        "title": str.title,
        "strip_spaces": lambda text: re.sub(r"\s+", "", text),
        "filter_special": lambda text: _SPECIAL_CHARS.sub("", text),
    }
    if mode not in funcs:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    func = funcs[mode]
    out = df.copy()
    out[column] = df[column].map(lambda v: func(str(v)) if pd.notna(v) else v)
    return out


def describe_rule(rule):
    rule_type = rule.get("type")
    column = rule.get("column")
    if rule_type == "mapping":
        return f"枚举值替换：字段={column}，映射条数={len(rule.get('mapping', {}))}"
    if rule_type == "numeric":
        mode = NUMERIC_MODE_LABELS.get(rule.get("mode"), rule.get("mode"))
        return f"数值格式化：字段={column}，方式={mode}，小数位={rule.get('decimals')}"
    if rule_type == "date":
        return f"日期标准化：字段={column}，格式={rule.get('format')}"
    if rule_type == "string":
        mode = STRING_MODE_LABELS.get(rule.get("mode"), rule.get("mode"))
        return f"字符串处理：字段={column}，方式={mode}"
    return f"未知规则：{rule}"


def apply_rule(df, rule):
    rule_type = rule.get("type")
    column = rule.get("column")
    if rule_type == "mapping":
        return replace_enum_values(df, column, rule["mapping"])
    if rule_type == "numeric":
        return format_numeric(df, column, rule["mode"], rule["decimals"])
    if rule_type == "date":
        return standardize_dates(df, column, rule["format"])
    if rule_type == "string":
        return process_strings(df, column, rule["mode"])
    raise ValueError(f"未知的格式规则类型：{rule_type}")


def apply_rules(df, rules):
    """Apply formatting rules in order. Returns (DataFrame, list_of_warning_messages)."""
    warnings_list = []
    out = df
    for rule in rules:
        column = rule.get("column")
        if column not in out.columns:
            warnings_list.append(f"字段 {column} 不存在，已跳过规则：{describe_rule(rule)}")
            continue
        try:
            out = apply_rule(out, rule)
        except ValueError as exc:
            warnings_list.append(f"规则应用失败（{describe_rule(rule)}）：{exc}")
    return out, warnings_list
