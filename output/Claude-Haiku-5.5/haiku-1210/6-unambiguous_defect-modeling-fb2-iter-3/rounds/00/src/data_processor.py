"""数据格式化与缺失值处理。"""
import os
import re
import warnings
from datetime import datetime

import pandas as pd
from pandas.api import types as ptypes

FILL_METHODS = ("mean", "median", "mode", "ffill", "bfill", "zero")
STRING_MODES = ("upper", "lower", "title", "trim", "remove_spaces", "filter_special")
NUMERIC_MODES = ("decimal", "percent", "scientific")
_SPECIAL_CHARS = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]")


def _check_column(df, column):
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def _numeric_series(df, column):
    _check_column(df, column)
    series = df[column]
    if not ptypes.is_numeric_dtype(series) or ptypes.is_bool_dtype(series):
        raise ValueError(f"字段 {column} 不是数值型字段。")
    return series


def _map_present(series, func):
    return series.map(lambda v: func(v) if pd.notna(v) else v)


def handle_missing_values_fill(df, column, method) -> pd.DataFrame:
    """使用指定方法填充字段缺失值，返回新的 DataFrame。

    method: mean / median / mode / ffill / bfill / zero
    """
    _check_column(df, column)
    result = df.copy()
    series = result[column]
    if method == "mean":
        _numeric_series(df, column)
        result[column] = series.fillna(series.mean())
    elif method == "median":
        _numeric_series(df, column)
        result[column] = series.fillna(series.median())
    elif method == "mode":
        modes = series.mode(dropna=True)
        if not modes.empty:
            result[column] = series.fillna(modes.iloc[0])
    elif method == "ffill":
        result[column] = series.ffill()
    elif method == "bfill":
        result[column] = series.bfill()
    elif method == "zero":
        _numeric_series(df, column)
        result[column] = series.fillna(0)
    else:
        raise ValueError(f"不支持的填充方法：{method}")
    return result


def delete_missing_rows(df, columns=None):
    """删除缺失记录；columns 为空时检查所有字段。"""
    if columns:
        for column in columns:
            _check_column(df, column)
    return df.dropna(subset=columns if columns else None).reset_index(drop=True)


def missing_statistics(df):
    """按字段与记录维度统计缺失情况。"""
    total = len(df)
    counts = df.isna().sum()
    ratios = [float(c) / total if total else 0.0 for c in counts.values]
    field_table = pd.DataFrame({
        "字段名": [str(c) for c in df.columns],
        "缺失数量": [int(c) for c in counts.values],
        "缺失比例": [round(r, 4) for r in ratios],
    })
    missing_records = int(df.isna().any(axis=1).sum()) if total else 0
    return {
        "fields": field_table,
        "missing_records": missing_records,
        "missing_record_ratio": (missing_records / total) if total else 0.0,
        "total_missing_cells": int(counts.sum()),
    }


def load_mapping_file(path):
    """读取映射表：第1列为原值，第2列为新值。"""
    suffix = os.path.splitext(path)[1].lower()
    if suffix == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif suffix in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 .csv/.xlsx/.xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列（原值、新值）。")
    mapping = {}
    for key, value in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(key):
            continue
        mapping[str(key).strip()] = "" if pd.isna(value) else str(value)
    if not mapping:
        raise ValueError("映射表中没有有效数据。")
    return mapping


def replace_by_mapping(df, column, mapping):
    """按映射表进行枚举值替换，返回新的 DataFrame。"""
    _check_column(df, column)
    result = df.copy()
    result[column] = _map_present(
        result[column],
        lambda v: mapping.get(str(v).strip(), v),
    )
    return result


def format_numeric(df, column, mode, decimals=2):
    """数值格式化：decimal(小数位数) / percent(百分比) / scientific(科学计数法)。"""
    if decimals < 0:
        raise ValueError("小数位数不能为负数。")
    series = _numeric_series(df, column)
    result = df.copy()
    if mode == "decimal":
        result[column] = series.round(decimals)
    elif mode == "percent":
        result[column] = _map_present(series, lambda v: f"{v * 100:.{decimals}f}%")
    elif mode == "scientific":
        result[column] = _map_present(series, lambda v: f"{v:.{decimals}e}")
    else:
        raise ValueError(f"不支持的数值格式化方式：{mode}")
    return result


def standardize_dates(df, column, date_format):
    """日期标准化。date_format 为 strftime 格式（如 %Y-%m-%d），无法解析的值保持原样。"""
    _check_column(df, column)
    try:
        datetime(2000, 1, 1).strftime(date_format)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{date_format}") from exc
    series = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    result = df.copy()
    output = series.astype(object).copy()
    mask = parsed.notna()
    output[mask] = parsed[mask].dt.strftime(date_format)
    result[column] = output
    return result


def _string_op(text, mode):
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return text.strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return _SPECIAL_CHARS.sub("", text)
    raise ValueError(f"不支持的字符串处理模式：{mode}")


def string_process(df, column, mode):
    """字符串处理：大小写转换、去空格、特殊字符过滤。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")
    result = df.copy()
    result[column] = _map_present(result[column].astype(object), lambda v: _string_op(str(v), mode))
    return result


def _apply_rule(df, rule):
    rule_type = rule["type"]
    column = rule["column"]
    if rule_type == "mapping":
        return replace_by_mapping(df, column, rule["mapping"])
    if rule_type == "numeric":
        return format_numeric(df, column, rule["mode"], rule["decimals"])
    if rule_type == "date":
        return standardize_dates(df, column, rule["date_format"])
    if rule_type == "string":
        return string_process(df, column, rule["mode"])
    raise ValueError(f"未知的格式化规则类型：{rule_type}")


def apply_formatting_rules(df, rules):
    """依次应用格式化规则；字段不存在的规则会被跳过。"""
    result = df
    for rule in rules:
        if rule["column"] not in result.columns:
            continue
        result = _apply_rule(result, rule)
    return result


def describe_rule(rule):
    """返回格式化规则的中文描述。"""
    rule_type = rule["type"]
    if rule_type == "mapping":
        return f"枚举替换 字段={rule['column']} 映射条目={len(rule['mapping'])}"
    if rule_type == "numeric":
        return f"数值格式化 字段={rule['column']} 方式={rule['mode']} 小数位={rule['decimals']}"
    if rule_type == "date":
        return f"日期标准化 字段={rule['column']} 格式={rule['date_format']}"
    if rule_type == "string":
        return f"字符串处理 字段={rule['column']} 模式={rule['mode']}"
    return str(rule)
