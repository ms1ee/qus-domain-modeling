"""数据拆分与导出模块：按分类字段拆分、工作表名称合法化、Excel 导出。"""
from __future__ import annotations

import os
import re
from typing import Any, Dict, List, Optional, Set

import pandas as pd

import data_processor as dp
from analysis import require_columns

MAX_SHEET_NAME_LENGTH = 31
INVALID_SHEET_CHARS = re.compile(r"[\\/*?:\[\]]")
INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\[\]]')


def sanitize_sheet_name(value: Any, used: Optional[Set[str]] = None) -> str:
    """
    将字段值转换为合法的 Excel 工作表名称：
    去除非法字符、去除首尾单引号、限制 31 个字符、避免 'History' 保留名、保证唯一。
    """
    name = INVALID_SHEET_CHARS.sub("_", str(value)).strip().strip("'")
    if not name:
        name = "Sheet"
    if name.lower() == "history":
        name = "History_"
    name = name[:MAX_SHEET_NAME_LENGTH]
    if used is not None:
        lowered = {u.lower() for u in used}
        candidate = name
        index = 1
        while candidate.lower() in lowered:
            suffix = f"_{index}"
            candidate = name[: MAX_SHEET_NAME_LENGTH - len(suffix)] + suffix
            index += 1
        used.add(candidate)
        name = candidate
    return name


def is_legal_sheet_name(name: str) -> bool:
    """判断工作表名称是否合法。"""
    if not name or len(name) > MAX_SHEET_NAME_LENGTH:
        return False
    if INVALID_SHEET_CHARS.search(name):
        return False
    if name.startswith("'") or name.endswith("'"):
        return False
    return name.lower() != "history"


def safe_filename(value: str) -> str:
    """将字段值转换为合法的文件名（不含扩展名）。"""
    name = INVALID_FILE_CHARS.sub("_", str(value)).strip()
    return name or "空值"


def split_by_field(df: pd.DataFrame, field: str) -> Dict[str, pd.DataFrame]:
    """按字段取值拆分数据集，空值归入 "空值" 组。"""
    require_columns(df, [field])
    keys = df[field].map(lambda v: "空值" if pd.isna(v) else str(v))
    groups: Dict[str, pd.DataFrame] = {}
    for key in keys.unique():
        groups[key] = df[keys == key].reset_index(drop=True)
    return groups


def export_split(
    df: pd.DataFrame,
    field: str,
    output_dir: str,
    rule: Optional[Dict[str, Any]] = None,
    check_sheet_name: bool = True,
) -> List[Dict[str, Any]]:
    """
    按字段值拆分导出，每个取值生成一个独立 Excel 文件，工作表名称使用字段值。
    返回 OutputFile 列表：[{"filePath", "worksheetName", "renamed"}]。
    """
    groups = split_by_field(df, field)
    if not groups:
        raise ValueError("没有可导出的数据")
    os.makedirs(output_dir, exist_ok=True)
    used_sheets: Set[str] = set()
    used_files: Set[str] = set()
    outputs: List[Dict[str, Any]] = []
    for key, part in groups.items():
        if check_sheet_name:
            sheet = sanitize_sheet_name(key, used_sheets)
        else:
            sheet = key
        base = safe_filename(key)
        file_name = base
        index = 1
        while file_name.lower() in {f.lower() for f in used_files}:
            file_name = f"{base}_{index}"
            index += 1
        used_files.add(file_name)
        path = os.path.join(output_dir, file_name + ".xlsx")
        out_df = dp.apply_formatting_rule(part, rule) if rule else part
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            out_df.to_excel(writer, sheet_name=sheet, index=False)
        outputs.append({
            "filePath": os.path.abspath(path),
            "worksheetName": sheet,
            "renamed": sheet != key,
        })
    return outputs


def export_dataset(
    df: pd.DataFrame,
    path: str,
    sheet_name: str = "Sheet1",
    rule: Optional[Dict[str, Any]] = None,
) -> str:
    """将当前数据集导出为单个 Excel 文件，可选应用格式化规则。"""
    if not path.lower().endswith(".xlsx"):
        path += ".xlsx"
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    out_df = dp.apply_formatting_rule(df, rule) if rule else df
    sheet = sanitize_sheet_name(sheet_name)
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        out_df.to_excel(writer, sheet_name=sheet, index=False)
    return os.path.abspath(path)
