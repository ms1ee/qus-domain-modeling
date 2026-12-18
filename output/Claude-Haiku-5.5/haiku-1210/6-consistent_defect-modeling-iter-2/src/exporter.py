"""数据拆分与导出模块：按字段拆分，导出为独立 Excel 文件或批量 CSV。"""
from __future__ import annotations

import os
from dataclasses import dataclass

import pandas as pd

from data_processor import DataFormattingRule, apply_formatting_rule
from utils import (
    is_legal_sheet_name,
    legal_sheet_name,
    safe_file_name,
    validate_delimiter,
    validate_encoding,
)


@dataclass
class ExportFile:
    file_name: str
    format: str
    path: str


def split_by_field(df: pd.DataFrame, field_name: str) -> dict:
    """按分类字段取值拆分数据，返回 {取值字符串: DataFrame}。"""
    if field_name not in df.columns:
        raise KeyError(f"字段不存在：{field_name}")
    groups = {}
    for value, part in df.groupby(field_name, sort=False, dropna=True):
        groups[str(value)] = part.reset_index(drop=True)
    if not groups:
        raise ValueError("拆分字段没有有效取值，无法拆分。")
    return groups


def _unique_base_name(base: str, used: set) -> str:
    name = base
    index = 2
    while name.lower() in used:
        name = f"{base}_{index}"
        index += 1
    used.add(name.lower())
    return name


def export_split_excel(groups: dict, output_dir: str,
                       rule: DataFormattingRule | None = None) -> list:
    """每个拆分取值输出一个独立 Excel 文件，工作表名使用合法化后的取值。"""
    os.makedirs(output_dir, exist_ok=True)
    files = []
    used = set()
    for key, part in groups.items():
        if not is_legal_sheet_name(key):
            print(f"提示：取值“{key}”不能直接作为工作表名，已自动修正。")
        sheet = legal_sheet_name(key)
        data = apply_formatting_rule(part, rule) if rule is not None else part
        base = _unique_base_name(safe_file_name(key), used)
        file_name = f"{base}.xlsx"
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        files.append(ExportFile(file_name=file_name, format="xlsx", path=os.path.abspath(path)))
    return files


def export_split_csv(groups: dict, output_dir: str, delimiter: str, encoding: str,
                     rule: DataFormattingRule | None = None) -> list:
    """批量导出 CSV 文件，每个拆分取值一个文件。"""
    validate_delimiter(delimiter)
    validate_encoding(encoding)
    os.makedirs(output_dir, exist_ok=True)
    files = []
    used = set()
    for key, part in groups.items():
        data = apply_formatting_rule(part, rule) if rule is not None else part
        base = _unique_base_name(safe_file_name(key), used)
        file_name = f"{base}.csv"
        path = os.path.join(output_dir, file_name)
        data.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        files.append(ExportFile(file_name=file_name, format="csv", path=os.path.abspath(path)))
    return files
