"""数据拆分与导出模块：按分类字段拆分，并导出为独立 Excel 文件。"""
from __future__ import annotations

import os
import re
from typing import Dict, Optional, Set

import pandas as pd

from .data_processor import apply_formatting

EMPTY_LABEL = "空值"
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/*?:"<>|]')
MAX_SHEET_LENGTH = 31


def _label(value: object) -> str:
    if pd.isna(value):
        return EMPTY_LABEL
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    text = str(value).strip()
    return text if text else EMPTY_LABEL


def split_by_column(df: pd.DataFrame, column: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，返回 {取值标签: 子数据集}（按出现顺序）。"""
    if column not in df.columns:
        raise KeyError(f"字段 '{column}' 不存在。")
    labels = df[column].map(_label)
    groups: Dict[str, pd.DataFrame] = {}
    for label in labels.unique():
        groups[label] = df[(labels == label).to_numpy()].copy()
    return groups


def sanitize_sheet_name(label: str, used: Set[str]) -> str:
    """将取值转换为合法的 Excel 工作表名（去除非法字符、限制长度、保证唯一）。"""
    name = INVALID_SHEET_CHARS.sub("_", str(label)).strip().strip("'")
    name = name[:MAX_SHEET_LENGTH] or EMPTY_LABEL
    candidate = name
    index = 1
    lowered = {u.lower() for u in used}
    while candidate.lower() in lowered:
        suffix = f"_{index}"
        candidate = name[:MAX_SHEET_LENGTH - len(suffix)] + suffix
        index += 1
        lowered = {u.lower() for u in used}
    used.add(candidate)
    return candidate


def sanitize_file_name(label: str) -> str:
    name = INVALID_FILE_CHARS.sub("_", str(label)).strip()
    return name[:100] or EMPTY_LABEL


def export_split(groups: Dict[str, pd.DataFrame], output_dir: str, base_name: str,
                 format_config: Optional[dict] = None) -> list:
    """将每个分组导出为独立 Excel 文件，工作表名为合法化后的取值。返回文件路径列表。"""
    os.makedirs(output_dir, exist_ok=True)
    paths = []
    used_files: Set[str] = set()
    for label, part in groups.items():
        data = apply_formatting(part, format_config) if format_config else part
        sheet = sanitize_sheet_name(label, set())
        file_stem = f"{sanitize_file_name(base_name)}_{sanitize_file_name(label)}"
        file_name = file_stem + ".xlsx"
        index = 1
        while file_name.lower() in used_files:
            file_name = f"{file_stem}_{index}.xlsx"
            index += 1
        used_files.add(file_name.lower())
        path = os.path.join(output_dir, file_name)
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            data.to_excel(writer, sheet_name=sheet, index=False)
        paths.append(path)
    return paths
