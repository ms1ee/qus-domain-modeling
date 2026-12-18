"""Data formatting: enumerated value mapping, number/date formats and string processing."""
import os
import re
import warnings
from datetime import datetime

import pandas as pd

from data_io import infer_data_type, NUMERIC, DATE
from models import FormattingRule

NUMBER_FORMATS = {"fixed": "定点小数", "percent": "百分比", "scientific": "科学计数法"}
DATE_PRESETS = {
    "iso": "%Y-%m-%d",
    "iso_datetime": "%Y-%m-%dT%H:%M:%S",
    "cn": "%Y年%m月%d日",
    "slash": "%Y/%m/%d",
    "compact": "%Y%m%d",
}
STRING_MODES = {
    "none": "不处理",
    "upper": "转大写",
    "lower": "转小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "remove_spaces": "去除所有空格",
    "filter_special": "过滤特殊字符",
}


def load_mapping_table(path: str) -> dict:
    """Load a mapping table: first column = original value, second column = replacement."""
    if not os.path.isfile(path):
        raise ValueError("映射表文件不存在。")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        table = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    elif ext in (".xlsx", ".xls"):
        table = pd.read_excel(path, dtype=str).fillna("")
    else:
        raise ValueError("映射表仅支持 .csv/.xlsx/.xls 格式。")
    if table.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原值、替换值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        key = str(old).strip()
        if key:
            mapping[key] = str(new)
    if not mapping:
        raise ValueError("映射表中没有有效的映射记录。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column, mapping: dict) -> pd.DataFrame:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")
    result = df.copy()
    result[column] = result[column].map(
        lambda v: mapping.get(str(v).strip(), v) if pd.notna(v) else v
    )
    return result


def format_numbers(df: pd.DataFrame, column, decimal_places: int = 2, number_format: str = "fixed") -> pd.DataFrame:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")
    if not 0 <= decimal_places <= 10:
        raise ValueError("小数位数应在 0 到 10 之间。")
    if number_format not in NUMBER_FORMATS:
        raise ValueError("数值格式无效。")
    result = df.copy()
    original = df[column]
    numeric = pd.to_numeric(original, errors="coerce")
    if number_format == "fixed":
        out = numeric.round(decimal_places)
    elif number_format == "percent":
        out = numeric.map(lambda x: f"{x * 100:.{decimal_places}f}%" if pd.notna(x) else x)
    else:
        out = numeric.map(lambda x: f"{x:.{decimal_places}e}" if pd.notna(x) else x)
    result[column] = out.where(numeric.notna(), original)
    return result


def validate_date_format(fmt: str) -> None:
    try:
        datetime(2000, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError as exc:
        raise ValueError(f"日期格式无效：{exc}") from exc


def standardize_dates(df: pd.DataFrame, column, date_format: str = "iso") -> pd.DataFrame:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")
    fmt = DATE_PRESETS.get(date_format, date_format)
    validate_date_format(fmt)
    result = df.copy()
    original = df[column]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(original, errors="coerce")
    values = [p.strftime(fmt) if pd.notna(p) else orig for p, orig in zip(parsed, original)]
    result[column] = values
    return result


def _apply_text_mode(text: str, mode: str) -> str:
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
        return re.sub(r"[^\w\u4e00-\u9fff]", "", text)
    return text


def process_strings(df: pd.DataFrame, column, mode: str) -> pd.DataFrame:
    if column not in df.columns:
        raise ValueError(f"字段“{column}”不存在。")
    if mode not in STRING_MODES:
        raise ValueError("字符串处理模式无效。")
    result = df.copy()
    if mode == "none":
        return result
    result[column] = df[column].map(
        lambda v: _apply_text_mode(str(v), mode) if pd.notna(v) else v
    )
    return result


def apply_formatting(df: pd.DataFrame, rule: FormattingRule, mapping: dict = None) -> pd.DataFrame:
    """Apply a formatting rule to every column according to its inferred data type."""
    result = df.copy()
    for col in df.columns:
        kind = infer_data_type(df[col])
        if kind == NUMERIC:
            result = format_numbers(result, col, rule.decimalPlaces, rule.numberFormat)
        elif kind == DATE:
            result = standardize_dates(result, col, rule.dateFormat)
        else:
            if mapping:
                result = replace_enum_values(result, col, mapping)
            if rule.stringProcessingMode != "none":
                result = process_strings(result, col, rule.stringProcessingMode)
    return result
