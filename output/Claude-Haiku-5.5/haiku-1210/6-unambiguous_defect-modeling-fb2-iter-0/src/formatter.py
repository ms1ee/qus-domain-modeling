"""Data formatting: enum mapping, numeric/date/string formatting and export formatting rules."""
import os
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

import data_loader
from data_loader import KIND_CATEGORICAL, KIND_DATE, KIND_NUMERIC

ISO_DATE_FORMAT = "%Y-%m-%d"

STRING_PROCESSING_MODES = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格",
    "strip": "去除所有空格",
    "filter": "过滤特殊字符（保留字母、数字、中文）",
}

_SPECIAL_CHAR_PATTERN = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")


@dataclass
class FormattingRule:
    decimal_places: Optional[int] = None
    percentage_format: bool = False
    scientific_notation: bool = False
    date_format: Optional[str] = None          # None 表示不处理，"ISO" 表示 ISO 8601
    string_processing_mode: Optional[str] = None

    def is_empty(self) -> bool:
        return (self.decimal_places is None and not self.percentage_format
                and not self.scientific_notation and not self.date_format
                and not self.string_processing_mode)

    def describe(self) -> List[str]:
        lines = []
        if self.decimal_places is not None:
            lines.append(f"小数位数：{self.decimal_places}")
        if self.percentage_format:
            lines.append("百分比格式：是")
        if self.scientific_notation:
            lines.append("科学计数法：是")
        if self.date_format:
            lines.append(f"日期格式：{self.date_format}")
        if self.string_processing_mode:
            lines.append(f"字符串处理：{STRING_PROCESSING_MODES.get(self.string_processing_mode, '')}")
        return lines or ["（未配置任何规则）"]


def _read_csv(path: str) -> pd.DataFrame:
    for encoding in ("utf-8-sig", "gbk"):
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别映射文件编码，请使用 UTF-8 或 GBK 编码。")


def load_mapping_table(path: str) -> Dict[str, str]:
    """读取枚举映射表：第一列为原始值，第二列为替换值。"""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"映射文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        df = _read_csv(path)
    elif ext in (".xlsx", ".xls"):
        df = pd.read_excel(path, dtype=str)
    else:
        raise ValueError("映射文件仅支持 .csv、.xlsx、.xls 格式。")
    if df.shape[1] < 2:
        raise ValueError("映射表至少需要两列：原始值、替换值。")
    df = df.iloc[:, :2].dropna(subset=[df.columns[0]])
    mapping: Dict[str, str] = {}
    for key, value in zip(df.iloc[:, 0], df.iloc[:, 1]):
        k = str(key).strip()
        v = "" if pd.isna(value) else str(value).strip()
        if k and k not in mapping:
            mapping[k] = v
    if not mapping:
        raise ValueError("映射表中没有有效的映射条目。")
    return mapping


def replace_enum_values(df: pd.DataFrame, column: str, mapping: Dict[str, str]) -> pd.DataFrame:
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    result = df.copy()

    def _replace(value):
        if pd.isna(value):
            return value
        return mapping.get(str(value).strip(), value)

    result[column] = result[column].map(_replace)
    return result


def format_numeric_column(series: pd.Series, decimal_places: Optional[int] = None,
                          percentage: bool = False, scientific: bool = False) -> pd.Series:
    """数值格式化。科学计数法优先于百分比格式。"""
    if decimal_places is not None and decimal_places < 0:
        raise ValueError("小数位数不能为负数。")
    numeric = pd.to_numeric(series, errors="coerce")
    if scientific:
        digits = 2 if decimal_places is None else decimal_places
        return numeric.map(lambda x: None if pd.isna(x) else f"{x:.{digits}e}")
    if percentage:
        digits = 2 if decimal_places is None else decimal_places
        return numeric.map(lambda x: None if pd.isna(x) else f"{x * 100:.{digits}f}%")
    if decimal_places is None:
        return numeric
    return numeric.round(decimal_places)


def standardize_dates(series: pd.Series, date_format: Optional[str] = None) -> pd.Series:
    """日期标准化。date_format 为空或 'ISO' 时输出 ISO 8601（YYYY-MM-DD），否则使用自定义 strftime 格式。
    无法解析的值保持原样。"""
    if not date_format or date_format.strip().upper() == "ISO":
        fmt = ISO_DATE_FORMAT
    else:
        fmt = date_format
    try:
        datetime(2000, 1, 1).strftime(fmt)
    except ValueError:
        raise ValueError(f"日期格式不合法：{fmt}")
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(series, errors="coerce")
    formatted = parsed.dt.strftime(fmt).astype(object)
    return formatted.where(parsed.notna(), series.astype(object))


def process_strings(series: pd.Series, mode: str) -> pd.Series:
    if mode not in STRING_PROCESSING_MODES:
        raise ValueError(f"不支持的字符串处理模式：{mode}")

    def _process(value):
        if pd.isna(value):
            return value
        text = str(value)
        if mode == "upper":
            return text.upper()
        if mode == "lower":
            return text.lower()
        if mode == "title":
            return text.title()
        if mode == "trim":
            return text.strip()
        if mode == "strip":
            return re.sub(r"\s+", "", text)
        return _SPECIAL_CHAR_PATTERN.sub("", text)

    return series.map(_process)


def apply_formatting_rule(df: pd.DataFrame, rule: FormattingRule,
                          columns: Optional[List[str]] = None) -> pd.DataFrame:
    """按字段类型批量应用格式化规则，返回新DataFrame。"""
    result = df.copy()
    targets = columns if columns else list(df.columns)
    for col in targets:
        if col not in result.columns:
            continue
        kind = data_loader.classify_column(result[col])
        if kind == KIND_NUMERIC and (rule.decimal_places is not None
                                     or rule.percentage_format or rule.scientific_notation):
            result[col] = format_numeric_column(result[col], rule.decimal_places,
                                                rule.percentage_format, rule.scientific_notation)
        elif kind == KIND_DATE and rule.date_format:
            result[col] = standardize_dates(result[col], rule.date_format)
        elif kind == KIND_CATEGORICAL and rule.string_processing_mode:
            result[col] = process_strings(result[col], rule.string_processing_mode)
    return result
