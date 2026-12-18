"""数据格式化模块：枚举值替换、数值格式化、日期标准化、字符串处理，以及格式化规则应用。"""
from __future__ import annotations

import json
import os
import re
import warnings

import pandas as pd

NUMERIC_MODES = ("fixed", "percent", "scientific")
STRING_MODES = ("upper", "lower", "title", "strip", "remove_spaces", "filter_special")
ISO_DATE = "%Y-%m-%d"
ISO_DATETIME = "%Y-%m-%dT%H:%M:%S"


def _check_column(df: pd.DataFrame, column: str) -> None:
    if column not in df.columns:
        raise KeyError(f"字段不存在：{column}")


def load_mapping(path: str) -> dict:
    """加载映射表。csv/xlsx：第一行为表头，第一列为原值，第二列为新值；json：对象（原值→新值）。"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict):
            raise ValueError("JSON 映射表必须是对象（键为原值，值为新值）。")
        return {str(k): v for k, v in data.items()}
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射表仅支持 csv、xlsx、xls 或 json 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、新值。")
    mapping = {}
    for original, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(original):
            continue
        mapping[str(original).strip()] = None if pd.isna(new) else str(new)
    if not mapping:
        raise ValueError("映射表中没有有效记录。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """枚举值替换：根据映射表替换字段中的值，未匹配的值保持不变。"""
    _check_column(df, column)
    out = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        return mapping[key] if key in mapping else value

    out[column] = out[column].map(_replace)
    return out


def format_numeric(df: pd.DataFrame, column: str, decimals: int = 2, mode: str = "fixed") -> pd.DataFrame:
    """数值格式化：固定小数位 / 百分比 / 科学计数法。"""
    _check_column(df, column)
    if not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError(f"字段“{column}”不是数值字段，无法格式化。")
    if mode not in NUMERIC_MODES:
        raise ValueError("数值格式模式无效。")
    if not isinstance(decimals, int) or not 0 <= decimals <= 10:
        raise ValueError("小数位数必须为 0 到 10 之间的整数。")
    out = df.copy()
    values = pd.to_numeric(out[column], errors="coerce")
    if mode == "fixed":
        out[column] = values.round(decimals)
    elif mode == "percent":
        out[column] = values.map(lambda x: None if pd.isna(x) else f"{x * 100:.{decimals}f}%")
    else:
        out[column] = values.map(lambda x: None if pd.isna(x) else f"{x:.{decimals}e}")
    return out


def standardize_dates(df: pd.DataFrame, column: str, fmt: str = ISO_DATE) -> pd.DataFrame:
    """日期标准化：统一为 ISO 8601 或自定义格式，无法解析的值置为空。"""
    _check_column(df, column)
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    out[column] = parsed.dt.strftime(fmt)
    return out


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、去除空格、过滤特殊字符。"""
    _check_column(df, column)
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")

    def _transform(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "strip":
            return text.strip()
        if mode == "remove_spaces":
            return re.sub(r"\s+", "", text)
        return re.sub(r"[^\w\s]", "", text)

    out = df.copy()
    out[column] = out[column].map(_transform)
    return out


def apply_format_rules(df: pd.DataFrame, rules: list | None) -> pd.DataFrame:
    """按顺序应用一组格式化规则；字段不存在的规则会被跳过。"""
    out = df
    for rule in rules or []:
        column = rule.get("column")
        if column not in out.columns:
            continue
        rtype = rule.get("type")
        if rtype == "mapping":
            out = replace_enum_values(out, column, rule["mapping"])
        elif rtype == "numeric":
            out = format_numeric(out, column, rule.get("decimals", 2), rule.get("mode", "fixed"))
        elif rtype == "date":
            out = standardize_dates(out, column, rule.get("format", ISO_DATE))
        elif rtype == "string":
            out = process_strings(out, column, rule["mode"])
        else:
            raise ValueError(f"未知的格式化规则类型：{rtype}")
    return out
