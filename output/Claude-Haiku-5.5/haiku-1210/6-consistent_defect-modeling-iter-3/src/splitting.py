"""数据拆分与导出模块：按字段拆分、独立Excel文件、CSV批量导出。"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Set

import pandas as pd

import formatting as fmt

EXCEL_SHEET_NAME_MAX_LENGTH = 31
EMPTY_VALUE_LABEL = "空值"
_INVALID_SHEET_CHARS = re.compile(r"[\[\]:*?/\\]")
_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


@dataclass
class ExportFile:
    file_path: str
    sheet_name: str


def split_by_field(df: pd.DataFrame, field_name: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {字段取值: 子数据集}。空值记为“空值”。"""
    if field_name not in df.columns:
        raise ValueError(f"字段 '{field_name}' 不存在。")
    keys = df[field_name].astype(object).where(df[field_name].notna(), EMPTY_VALUE_LABEL)
    keys = keys.astype(str)
    groups: Dict[str, pd.DataFrame] = {}
    for key, group in df.groupby(keys, sort=True):
        groups[str(key)] = group.reset_index(drop=True)
    return groups


def legal_sheet_name(value: object, used: Set[str]) -> str:
    """将字段取值转换为合法且唯一的Excel工作表名称。"""
    name = _INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = EMPTY_VALUE_LABEL
    name = name[:EXCEL_SHEET_NAME_MAX_LENGTH]
    candidate = name
    index = 1
    lowered = {item.lower() for item in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[:EXCEL_SHEET_NAME_MAX_LENGTH - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def _safe_stem(value: str) -> str:
    stem = _INVALID_FILE_CHARS.sub("_", str(value)).strip("_")[:50]
    return stem or EMPTY_VALUE_LABEL


def _unique_path(path: str, used: Set[str]) -> str:
    base, ext = os.path.splitext(path)
    candidate = path
    index = 1
    while candidate.lower() in used:
        candidate = f"{base}_{index}{ext}"
        index += 1
    used.add(candidate.lower())
    return candidate


def _prepare(df: pd.DataFrame, rule: Optional[fmt.FormattingRule]) -> pd.DataFrame:
    return fmt.apply_formatting_rule(df, rule) if rule is not None else df


def export_split_excel(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                       rule: Optional[fmt.FormattingRule] = None) -> List[ExportFile]:
    """每个拆分组输出为独立Excel文件，工作表名称使用合法的字段取值。"""
    os.makedirs(output_dir, exist_ok=True)
    used_sheets: Set[str] = set()
    used_paths: Set[str] = set()
    exported: List[ExportFile] = []
    for key, group in groups.items():
        sheet = legal_sheet_name(key, used_sheets)
        out_df = _prepare(group, rule)
        path = _unique_path(os.path.join(output_dir, f"{base_name}_{_safe_stem(key)}.xlsx"), used_paths)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet, index=False)
        exported.append(ExportFile(file_path=os.path.abspath(path), sheet_name=sheet))
    return exported


def export_split_csv(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                     delimiter: str, encoding: str,
                     rule: Optional[fmt.FormattingRule] = None) -> List[ExportFile]:
    """每个拆分组批量导出为CSV文件。"""
    os.makedirs(output_dir, exist_ok=True)
    used_paths: Set[str] = set()
    exported: List[ExportFile] = []
    for key, group in groups.items():
        out_df = _prepare(group, rule)
        path = _unique_path(os.path.join(output_dir, f"{base_name}_{_safe_stem(key)}.csv"), used_paths)
        out_df.to_csv(path, sep=delimiter, encoding=encoding, index=False)
        exported.append(ExportFile(file_path=os.path.abspath(path), sheet_name=""))
    return exported


def export_single_excel(df: pd.DataFrame, file_path: str, sheet_name: str,
                        rule: Optional[fmt.FormattingRule] = None) -> ExportFile:
    """将单个数据集导出为Excel文件。"""
    directory = os.path.dirname(os.path.abspath(file_path))
    os.makedirs(directory, exist_ok=True)
    used: Set[str] = set()
    sheet = legal_sheet_name(sheet_name, used)
    out_df = _prepare(df, rule)
    with pd.ExcelWriter(file_path, engine="openpyxl") as writer:
        out_df.to_excel(writer, sheet_name=sheet, index=False)
    return ExportFile(file_path=os.path.abspath(file_path), sheet_name=sheet)
