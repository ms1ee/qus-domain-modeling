"""Data formatting: enum replacement, numeric formatting, date standardisation, string processing."""

import os
import re
import warnings

import pandas as pd

NUMERIC_FORMAT_MODES = ("decimal", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "remove_special")
DATE_FORMATS = {"iso": "%Y-%m-%d", "iso_datetime": "%Y-%m-%dT%H:%M:%S"}


def _check_column(df, column):
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")


def _lookup(value, mapping):
    if value in mapping:
        return mapping[value]
    if str(value) in mapping:
        return mapping[str(value)]
    return value


def replace_enum(df, column, mapping):
    """Replace enumerated values using a {old: new} mapping."""
    _check_column(df, column)
    if not isinstance(mapping, dict) or not mapping:
        raise ValueError("映射表不能为空。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _lookup(v, mapping))
    return result


def _read_table(path, encoding="utf-8-sig"):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path, dtype=str)
    if ext == ".csv":
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            return pd.read_csv(path, dtype=str, encoding="gbk")
    raise ValueError("映射文件仅支持 .csv、.xlsx、.xls 格式。")


def load_mapping_file(path):
    """Load a mapping table. The first row is treated as a header; column 1 = original, column 2 = new."""
    if not path or not os.path.isfile(path):
        raise ValueError(f"映射文件不存在：{path}")
    table = _read_table(path)
    if table.shape[1] < 2:
        raise ValueError("映射文件至少需要两列（原值、新值）。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = "" if pd.isna(new) else str(new).strip()
    if not mapping:
        raise ValueError("映射文件中没有有效的映射记录。")
    return mapping


def _format_one_number(value, decimals, mode):
    if value is None or (not isinstance(value, str) and pd.isna(value)):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    if mode == "decimal":
        return round(number, decimals)
    if mode == "percent":
        return f"{number * 100:.{decimals}f}%"
    return f"{number:.{decimals}e}"


def format_numeric(df, column, decimals=2, mode="decimal"):
    """Format a numeric column: decimal places, percentage or scientific notation."""
    _check_column(df, column)
    if mode not in NUMERIC_FORMAT_MODES:
        raise ValueError("数值格式模式无效，可选：decimal、percent、scientific。")
    if not isinstance(decimals, int) or isinstance(decimals, bool) or not 0 <= decimals <= 10:
        raise ValueError("小数位数应为0到10之间的整数。")
    result = df.copy()
    result[column] = result[column].map(lambda v: _format_one_number(v, decimals, mode))
    return result


def standardize_dates(df, column, output_format="iso"):
    """Standardise a date column. output_format: 'iso', 'iso_datetime' or a custom strftime pattern."""
    _check_column(df, column)
    fmt = DATE_FORMATS.get(output_format, output_format)
    try:
        pd.Timestamp("2000-01-01").strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{fmt}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt)
    result = df.copy()
    result[column] = formatted.where(parsed.notna(), series)
    return result


def _string_op(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return " ".join(text.split())
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "remove_special":
        return re.sub(r"[^\w\s]", "", text)
    raise ValueError(f"字符串处理模式无效：{mode}")


def process_strings(df, column, mode="trim"):
    """Process text values: case conversion, space removal or special character filtering."""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效，可选：" + "、".join(STRING_MODES))
    result = df.copy()
    result[column] = result[column].map(
        lambda v: v if (not isinstance(v, str) and pd.isna(v))
        else _string_op(str(v), mode)
    )
    return result


def apply_format_rules(df, rules):
    """Apply a list of recorded formatting rules in order."""
    result = df
    for rule in rules:
        kind = rule.get("type")
        if kind == "mapping":
            result = replace_enum(result, rule["column"], rule["mapping"])
        elif kind == "numeric":
            result = format_numeric(result, rule["column"],
                                    rule.get("decimals", 2), rule.get("mode", "decimal"))
        elif kind == "date":
            result = standardize_dates(result, rule["column"], rule.get("format", "iso"))
        elif kind == "string":
            result = process_strings(result, rule["column"], rule.get("mode", "trim"))
        else:
            raise ValueError(f"未知的格式规则类型：{kind}")
    return result
