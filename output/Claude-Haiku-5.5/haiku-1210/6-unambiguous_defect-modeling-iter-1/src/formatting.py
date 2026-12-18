"""数据格式操作模块：枚举值替换、数值格式化、日期标准化、字符串处理与格式化规则。"""

import os
import re
import warnings
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import pandas as pd

from analysis import to_numeric_series
from cli_utils import ValidationError
from importer import infer_data_type

STRING_MODE_LABELS = {
    "upper": "转换为大写",
    "lower": "转换为小写",
    "title": "首字母大写",
    "trim": "去除首尾空格并压缩中间空格",
    "remove_spaces": "去除所有空白字符",
    "filter_special": "过滤特殊字符（保留文字、数字、下划线与空格）",
}
DATE_FORMAT_ISO = "%Y-%m-%d"
DATE_FORMAT_ISO_DATETIME = "%Y-%m-%dT%H:%M:%S"


def load_mapping_table(path: str) -> dict:
    """读取映射表（第一列原值，第二列新值），返回字典。"""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            try:
                table = pd.read_csv(path, dtype=str, encoding="utf-8-sig")
            except UnicodeDecodeError:
                table = pd.read_csv(path, dtype=str, encoding="gbk")
        else:
            table = pd.read_excel(path, dtype=str)
    except Exception as exc:
        raise ValidationError(f"无法读取映射表：{exc}")
    if table.shape[1] < 2:
        raise ValidationError("映射表至少需要两列：第一列为原值，第二列为新值。")
    mapping = {}
    for old, new in zip(table.iloc[:, 0], table.iloc[:, 1]):
        if pd.isna(old):
            continue
        mapping[str(old).strip()] = None if pd.isna(new) else str(new)
    if not mapping:
        raise ValidationError("映射表中没有有效条目。")
    return mapping


def replace_enumerated_values(df: pd.DataFrame, column: str, mapping: dict) -> pd.DataFrame:
    """按映射表替换枚举值，未匹配的值保持不变。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    out = df.copy()

    def _map(value):
        if pd.isna(value):
            return value
        key = str(value).strip()
        return mapping[key] if key in mapping else value

    out[column] = out[column].map(_map)
    return out


def format_numeric(df: pd.DataFrame, column: str, decimal_places: int = 2,
                   percentage: bool = False, scientific: bool = False) -> pd.DataFrame:
    """数值格式化：保留小数位，可选百分比或科学计数法输出。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    num = to_numeric_series(df[column])
    if num is None:
        raise ValueError(f"字段「{column}」不是数值型字段。")
    if percentage and scientific:
        raise ValidationError("百分比与科学计数法不能同时使用。")
    out = df.copy()
    if percentage:
        out[column] = num.map(lambda v: None if pd.isna(v) else f"{v * 100:.{decimal_places}f}%")
    elif scientific:
        out[column] = num.map(lambda v: None if pd.isna(v) else f"{v:.{decimal_places}e}")
    else:
        out[column] = num.round(decimal_places)
    return out


def validate_date_format(fmt: str) -> None:
    if not fmt:
        raise ValidationError("日期格式不能为空。")
    try:
        datetime(2024, 1, 2, 3, 4, 5).strftime(fmt)
    except ValueError as exc:
        raise ValidationError(f"日期格式不合法：{exc}")


def standardize_dates(df: pd.DataFrame, column: str, date_format: str = DATE_FORMAT_ISO) -> pd.DataFrame:
    """日期标准化：解析为日期后按指定格式输出（默认 ISO 8601 日期）。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    validate_date_format(date_format)
    out = df.copy()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        parsed = pd.to_datetime(out[column], errors="coerce")
    out[column] = parsed.map(lambda v: None if pd.isna(v) else v.strftime(date_format))
    return out


def _transform_text(text: str, mode: str) -> str:
    if mode == "upper":
        return text.upper()
    if mode == "lower":
        return text.lower()
    if mode == "title":
        return text.title()
    if mode == "trim":
        return re.sub(r"\s+", " ", text).strip()
    if mode == "remove_spaces":
        return re.sub(r"\s+", "", text)
    if mode == "filter_special":
        return re.sub(r"[^\w\s]", "", text)
    raise ValueError(f"不支持的字符串处理方式：{mode}")


def process_strings(df: pd.DataFrame, column: str, mode: str) -> pd.DataFrame:
    """字符串处理：大小写转换、空格处理、特殊字符过滤。"""
    if column not in df.columns:
        raise ValueError(f"字段不存在：{column}")
    if mode not in STRING_MODE_LABELS:
        raise ValueError(f"不支持的字符串处理方式：{mode}")
    out = df.copy()
    out[column] = out[column].map(lambda v: v if pd.isna(v) else _transform_text(str(v), mode))
    return out


@dataclass
class FormattingRule:
    """格式化规则，可应用于 DataFrame（导出前使用）。"""
    decimal_places: Optional[int] = None
    is_percentage: bool = False
    is_scientific: bool = False
    date_format: Optional[str] = None
    string_mode: Optional[str] = None
    enum_mappings: dict = field(default_factory=dict)

    def apply(self, df: pd.DataFrame, columns=None) -> pd.DataFrame:
        out = df.copy()
        targets = list(columns) if columns else list(out.columns)
        for col in targets:
            if col not in out.columns:
                continue
            if col in self.enum_mappings:
                out = replace_enumerated_values(out, col, self.enum_mappings[col])
            kind = infer_data_type(out[col])
            if kind == "date" and self.date_format:
                out = standardize_dates(out, col, self.date_format)
            elif kind == "numerical" and (
                self.decimal_places is not None or self.is_percentage or self.is_scientific
            ):
                dp = self.decimal_places if self.decimal_places is not None else 2
                out = format_numeric(out, col, dp, self.is_percentage, self.is_scientific)
            if self.string_mode and kind == "categorical":
                out = process_strings(out, col, self.string_mode)
        return out
