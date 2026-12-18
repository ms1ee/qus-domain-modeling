"""导出模块：Excel 导出、按字段拆分导出（工作表或批量 CSV）。"""
from __future__ import annotations

import codecs
import os
import re
from typing import Dict, List, Optional, Set

import pandas as pd

from data_processor import apply_formatting_rule
from models import FormattingRule

_ILLEGAL_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
_ILLEGAL_FILE_CHARS = re.compile(r'[\\/:*?"<>|\r\n\t]')
MAX_SHEET_NAME_LENGTH = 31


def validate_encoding(encoding: str) -> str:
    try:
        codecs.lookup(encoding)
    except LookupError:
        raise ValueError(f"不支持的编码：{encoding}")
    return encoding


def _ensure_parent(path: str) -> None:
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)


def make_sheet_name(value, used: Set[str]) -> str:
    """将字段值转换为合法的 Excel 工作表名（去除非法字符、限制 31 字符、保证唯一）。"""
    base = _ILLEGAL_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not base:
        base = "Sheet"
    base = base[:MAX_SHEET_NAME_LENGTH]
    name = base
    lowered = {u.lower() for u in used}
    index = 1
    while name.lower() in lowered:
        index += 1
        suffix = f"_{index}"
        name = base[:MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
    used.add(name)
    return name


def _make_file_name(value, used_lower: Set[str]) -> str:
    base = _ILLEGAL_FILE_CHARS.sub("_", str(value)).strip() or "group"
    name = base
    index = 1
    while name.lower() in used_lower:
        index += 1
        name = f"{base}_{index}"
    used_lower.add(name.lower())
    return name


def split_dataframe(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按字段值拆分数据集，忽略缺失值。"""
    if field not in df.columns:
        raise KeyError(f"字段不存在：{field}")
    result: Dict[str, pd.DataFrame] = {}
    for value, part in df.dropna(subset=[field]).groupby(field, sort=False):
        result[str(value)] = part.copy()
    return result


def export_excel(df: pd.DataFrame, path: str, rule: Optional[FormattingRule] = None) -> str:
    """导出为单个 Excel 文件；rule 不为空时应用格式化规则。"""
    _ensure_parent(path)
    output = apply_formatting_rule(df, rule) if rule else df
    output.to_excel(path, index=False, sheet_name="数据")
    return path


def export_split_excel(df: pd.DataFrame, field: str, path: str,
                       rule: Optional[FormattingRule] = None) -> Dict[str, str]:
    """按字段值拆分，每个值写入一个工作表（工作表名为合法化后的字段值）。返回 {字段值: 工作表名}。"""
    groups = split_dataframe(df, field)
    if not groups:
        raise ValueError("拆分字段没有有效值。")
    _ensure_parent(path)
    used: Set[str] = set()
    mapping: Dict[str, str] = {}
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for value, part in groups.items():
            sheet = make_sheet_name(value, used)
            output = apply_formatting_rule(part, rule) if rule else part
            output.to_excel(writer, sheet_name=sheet, index=False)
            mapping[value] = sheet
    return mapping


def export_csv(df: pd.DataFrame, path: str, delimiter: str = ",",
               encoding: str = "utf-8-sig", rule: Optional[FormattingRule] = None) -> str:
    """导出为 CSV 文件。"""
    validate_encoding(encoding)
    if delimiter == "":
        raise ValueError("分隔符不能为空。")
    _ensure_parent(path)
    output = apply_formatting_rule(df, rule) if rule else df
    output.to_csv(path, sep=delimiter, encoding=encoding, index=False)
    return path


def export_split_csv(df: pd.DataFrame, field: str, directory: str, delimiter: str,
                     encoding: str, rule: Optional[FormattingRule] = None) -> List[str]:
    """按字段值拆分并批量导出为多个 CSV 文件，返回文件路径列表。"""
    validate_encoding(encoding)
    groups = split_dataframe(df, field)
    if not groups:
        raise ValueError("拆分字段没有有效值。")
    os.makedirs(directory, exist_ok=True)
    used_lower: Set[str] = set()
    paths: List[str] = []
    for value, part in groups.items():
        file_name = _make_file_name(value, used_lower)
        path = os.path.join(directory, f"{file_name}.csv")
        export_csv(part, path, delimiter, encoding, rule)
        paths.append(path)
    return paths
